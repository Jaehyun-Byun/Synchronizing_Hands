"""7동작 시연(demo7) 암밴드 전용 파이프라인 통합 검증.

실제 LoLin32 Lite 암밴드(EMG ×2 + FSR ×4 + IMU ×1, 손끝 FSR 없음) 신호로
7가지 시연 동작(IDLE, DRIVER, SUPPORT_UP, PRESS_DOWN, HAND_0, HAND_1, HAND_5)의
특징 추출 → 다중 클래스 RF 학습/평가 → 다중 안정화 추론 → 대시보드 개별 재녹화 초기화까지 검증한다.
"""

from __future__ import annotations

import math
import random
import tempfile
import unittest
from pathlib import Path
from typing import List, Tuple

from main.config import DEMO_CLASSES, FEATURE_NAMES_DEMO7
from main.engine import presets
from main.engine.calibration import CalibrationProfile
from main.engine.dataset import build_dataset, records_from_jsonl
from main.engine.model import WrenchClassifier
from main.engine.recognizer import WrenchRecognizer
from main.engine.stabilizer import MultiClassStabilizer
from main.hub.core import Hub
from main.hub.dashboard_view import DashboardView
from main.link.packets import SensorPacket
from main.link.recording import PacketRecorder


def _make_armband_packets(action: str, duration_s: float = 5.0, seed: int = 1, start_seq: int = 0) -> List[SensorPacket]:
    """7채널 암밴드 전용(손끝 tip=0, IMU2=0) 현실적 합성 패킷을 생성한다."""
    rng = random.Random(seed)
    n_pkts = int(round(duration_s * 50.0))
    pkts: List[SensorPacket] = []

    # 각 동작의 고유한 물리 패턴 (EMG1 손바닥 굽힘근, EMG2 손등 폄근, FSR1..4 공간 패턴, 중력 벡터, 자이로)
    profiles = {
        "IDLE":       dict(e1=10.0,  e2=10.0,  fmg=(20, 20, 20, 20),     acc=(0.0, 0.95, 0.25),  gyro_amp=3.0),
        "DRIVER":     dict(e1=160.0, e2=135.0, fmg=(240, 220, 210, 250), acc=(0.15, 0.96, 0.15), gyro_amp=190.0),
        "SUPPORT_UP": dict(e1=185.0, e2=90.0,  fmg=(330, 310, 120, 290), acc=(0.05, 0.12, 0.98), gyro_amp=8.0),
        "PRESS_DOWN": dict(e1=155.0, e2=175.0, fmg=(140, 290, 340, 280), acc=(0.08, 0.15, -0.97), gyro_amp=9.0),
        "HAND_0":     dict(e1=265.0, e2=120.0, fmg=(390, 360, 350, 380), acc=(0.85, 0.45, 0.22), gyro_amp=6.0),
        "HAND_1":     dict(e1=130.0, e2=195.0, fmg=(310, 110, 95, 190),  acc=(0.82, 0.48, 0.24), gyro_amp=6.0),
        "HAND_5":     dict(e1=65.0,  e2=275.0, fmg=(80, 230, 360, 120),  acc=(0.84, 0.46, 0.25), gyro_amp=6.0),
    }
    p = profiles[action]

    for i in range(n_pkts):
        t0 = i * 0.02
        emg1 = []
        emg2 = []
        for s in range(20):
            ts = t0 + s * 0.001
            # 120 Hz + 210 Hz 고주파 근전도 패턴 (20 Hz HPF를 온전히 통과)
            w1 = math.sin(2 * math.pi * 115.0 * ts) + 0.5 * math.sin(2 * math.pi * 230.0 * ts)
            w2 = math.sin(2 * math.pi * 135.0 * ts) + 0.5 * math.sin(2 * math.pi * 260.0 * ts)
            emg1.append(int(round(2048 + p["e1"] * w1 + rng.gauss(0, 6))))
            emg2.append(int(round(2048 + p["e2"] * w2 + rng.gauss(0, 6))))

        slow = []
        for k in range(2):
            ts = t0 + k * 0.01
            fmg = [max(0, int(round(v + rng.gauss(0, 12)))) for v in p["fmg"]]
            tip = [0, 0, 0, 0]  # 실제 암밴드에는 손끝 FSR 없음
            if action == "DRIVER":
                gy = p["gyro_amp"] * math.sin(2 * math.pi * 1.8 * ts)
                gx = rng.gauss(0, 12)
                gz = rng.gauss(0, 10)
            else:
                gx = rng.gauss(0, p["gyro_amp"] * 0.4)
                gy = rng.gauss(0, p["gyro_amp"] * 0.4)
                gz = rng.gauss(0, p["gyro_amp"] * 0.4)
            ax = p["acc"][0] + rng.gauss(0, 0.03)
            ay = p["acc"][1] + rng.gauss(0, 0.03)
            az = p["acc"][2] + rng.gauss(0, 0.03)
            slow.append({
                "fmg": fmg,
                "tip": tip,
                "acc_g": (ax, ay, az),
                "gyro_dps": (gx, gy, gz),
            })

        pkts.append(SensorPacket(
            seq=(start_seq + i) & 0xFFFF,
            t_ms=int(round(t0 * 1000)),
            emg1=tuple(emg1),
            emg2=tuple(emg2),
            slow_frames=tuple(slow),
        ))
    return pkts


class TestDemo7Multiclass(unittest.TestCase):
    def test_demo7_train_recognize_and_dashboard_clear_label(self) -> None:
        pr = presets.get("demo7")
        self.assertEqual(tuple(pr.features), tuple(FEATURE_NAMES_DEMO7))
        self.assertEqual(tuple(pr.classes), tuple(DEMO_CLASSES))
        self.assertFalse(pr.config.gate.enabled)

        calib = CalibrationProfile()

        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = Path(tmpdir)
            sess_path = data_dir / "sessions" / "20261216_demo7_test.jsonl"
            sess_path.parent.mkdir(parents=True, exist_ok=True)

            seq = 0
            with PacketRecorder(sess_path, header={"source": "live", "preset": "demo7"}) as rec:
                for blk, cls in enumerate(DEMO_CLASSES, start=1):
                    pkts = _make_armband_packets(cls, duration_s=5.5, seed=100 + blk, start_seq=seq)
                    seq += len(pkts)
                    for pkt in pkts:
                        rec.write(pkt, label=cls, sublabel=cls.lower(), block_id=blk)

            _, recs = records_from_jsonl(sess_path)
            ds = build_dataset(recs, calib=calib, preset=pr)
            self.assertEqual(len(ds.X[0]), len(FEATURE_NAMES_DEMO7))
            self.assertEqual(set(ds.y), set(DEMO_CLASSES))

            clf = WrenchClassifier(pr.config.model, feature_names=pr.features, preset="demo7")
            rep = clf.fit_and_evaluate(ds.X, ds.y, ds.blocks, sublabels=ds.subs)
            self.assertIsNotNone(rep)
            self.assertGreaterEqual(rep.rf_accuracy, 0.90, f"demo7 정확도 부족: {rep.rf_accuracy}")
            self.assertGreaterEqual(rep.wrench_f1, 0.90, f"demo7 Macro F1 부족: {rep.wrench_f1}")
            for cls in DEMO_CLASSES:
                self.assertIn(cls, rep.sublabel_recall)
                self.assertGreaterEqual(rep.sublabel_recall[cls], 0.85, f"{cls} 재현율 부족")

            # 실시간 WrenchRecognizer 다중 클래스 추론 검증
            recog = WrenchRecognizer(calib, clf, pr.config)
            for target in ("DRIVER", "SUPPORT_UP", "PRESS_DOWN", "HAND_0", "HAND_1", "HAND_5", "IDLE"):
                recog.reset()
                frames = []
                for pkt in _make_armband_packets(target, duration_s=2.2, seed=900):
                    fr = recog.step_packet(pkt.emg1, pkt.emg2, pkt.slow_frames, seq=pkt.seq)
                    if fr is not None:
                        frames.append(fr)
                self.assertTrue(frames, f"{target}: 프레임 없음")
                last = frames[-1]
                self.assertEqual(last.active_class, target, f"기대={target}, 실제={last.active_class}, probs={last.probs}")
                self.assertEqual(last.state, 0 if target == "IDLE" else 1)

            # DashboardView 계약 + 개별 동작 재녹화 초기화(clear_label) 검증
            hub = Hub(data_dir, udp=False)
            hub.preset = pr
            hub.cfg = pr.config
            hub.clf = clf
            hub.recognizer = WrenchRecognizer(calib, clf, pr.config)
            view = DashboardView(hub)

            for pkt in _make_armband_packets("SUPPORT_UP", duration_s=1.8, seed=77):
                hub.on_packet(pkt)
            st = view.full_state()
            self.assertEqual(len(st["demo_record_labels"]), 7)
            self.assertEqual(len(st["grav"]), 3)
            self.assertTrue(st["infer"]["multiclass"])
            self.assertEqual(st["infer"]["display_cls"], "SUPPORT_UP")

            # HAND_1 만 비우고 나머지 6개 동작은 유지되는지 검증
            before = view._dataset(force=True)["by_label"]
            self.assertGreater(before.get("HAND_1", 0), 10)
            self.assertGreater(before.get("DRIVER", 0), 10)
            res = view.clear_label_recordings("HAND_1")
            self.assertTrue(res["ok"])
            after = res["dataset"]["by_label"]
            self.assertEqual(after.get("HAND_1", 0), 0)
            self.assertEqual(after.get("DRIVER", 0), before["DRIVER"])

    def test_multiclass_stabilizer_prevents_single_frame_glitch(self) -> None:
        cfg = presets.get("demo7").config.hysteresis
        fsm = MultiClassStabilizer(cfg)
        # 1프레임 스파이크는 무시해야 함
        st1 = fsm.update({"IDLE": 0.1, "HAND_0": 0.9})
        self.assertEqual(st1.active_class, "IDLE")
        # 연속 프레임으로 HAND_0이 유지되면 확정
        for _ in range(5):
            st1 = fsm.update({"IDLE": 0.05, "HAND_0": 0.95})
        self.assertEqual(st1.active_class, "HAND_0")
        self.assertGreater(st1.active_prob, 0.8)
        # 1프레임 IDLE 잡음에도 흔들리지 않아야 함
        st2 = fsm.update({"IDLE": 0.7, "HAND_0": 0.3})
        self.assertEqual(st2.active_class, "HAND_0")


if __name__ == "__main__":
    unittest.main()
