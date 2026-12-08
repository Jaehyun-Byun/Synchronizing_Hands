"""Test 06 — Full End-to-End Training (Block-Wise CV), Multi-Grip Recall & Live Stream Stability."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from Hands_WRENCH.sim.synthetic_bench import build_synthetic_dataset
from Hands_WRENCH.config import WrenchConfig
from Hands_WRENCH.engine.calibration import compute_calibration
from Hands_WRENCH.engine.stabilizer import STATE_IDLE, STATE_WRENCH
from Hands_WRENCH.engine.model import WrenchClassifier
from Hands_WRENCH.engine.recognizer import WrenchRecognizer
from Hands_WRENCH.sim.synthetic_bench import SyntheticBench


class TestEndToEndPipeline(unittest.TestCase):
    def test_blockwise_training_and_continuous_multigrip_stream(self) -> None:
        cfg = WrenchConfig()
        X, y, blocks, subs = build_synthetic_dataset(cfg, seed=77)

        clf = WrenchClassifier(cfg.model)
        report = clf.fit_and_evaluate(X, y, blocks, sublabels=subs, infer_hz=cfg.sampling.infer_hz)

        # 1. Honest block-wise metrics & multi-grip recall (including thumb-push N_tip=1!)
        self.assertGreaterEqual(report.wrench_f1, 0.95, f"Low WRENCH F1:\n{report.format_summary()}")
        self.assertGreaterEqual(
            report.sublabel_recall.get("wrench_thumb_push", 0.0),
            0.95,
            f"Thumb-push recall failed:\n{report.format_summary()}",
        )
        self.assertGreaterEqual(
            report.sublabel_recall.get("wrench_power_ratchet", 0.0),
            0.95,
            f"Power-ratchet recall failed:\n{report.format_summary()}",
        )
        self.assertGreaterEqual(
            report.sublabel_recall.get("wrench_slow_spanner", 0.0),
            0.85,
            f"Slow-spanner recall failed:\n{report.format_summary()}",
        )
        self.assertLessEqual(report.false_alarms_per_min, 2.0)

        # 2. Save & reload model integrity
        with tempfile.TemporaryDirectory() as tmp:
            mpath = Path(tmp) / "rf_wrench_v2.pkl"
            clf.save(mpath)
            loaded_clf = WrenchClassifier.load(mpath, cfg=cfg.model)

        # 3. Continuous unseen stream: IDLE -> WAVE_EMPTY -> WRENCH_THUMB_PUSH -> WRENCH_SLOW_SPANNER -> IDLE
        bench = SyntheticBench(seed=999)  # brand-new seed unseen during training!
        rest = bench.generate_scenario("CALIB_REST", 2.0)
        grip = bench.generate_scenario("CALIB_GRIP", 3.0)
        calib = compute_calibration(
            rest_emg1=[v for p in rest for v in p.emg1],
            rest_emg2=[v for p in rest for v in p.emg2],
            rest_fmg=[fr["fmg"] for p in rest for fr in p.slow_frames],
            rest_tip=[fr["tip"] for p in rest for fr in p.slow_frames],
            rest_gyro=[fr["gyro_dps"] for p in rest for fr in p.slow_frames],
            grip_emg1=[v for p in grip for v in p.emg1],
            grip_emg2=[v for p in grip for v in p.emg2],
            grip_fmg=[fr["fmg"] for p in grip for fr in p.slow_frames],
            grip_tip=[fr["tip"] for p in grip for fr in p.slow_frames],
        )

        rec = WrenchRecognizer(calib=calib, classifier=loaded_clf, cfg=cfg)
        segments = [
            ("IDLE", 3.0, (0, 0, 1)),
            ("WRENCH_THUMB_PUSH", 4.0, (0.5, -0.5, 0.7)),       # Fast entry from IDLE + unseen bolt + N_tip=1!
            ("WRENCH_SLOW_SPANNER", 5.0, (-0.3, 0.8, 0.5)),     # Slow pull + 0.35 s re-grip dips!
            ("IDLE", 3.0, (0, 0, 1)),                           # Clean exit back to IDLE
            ("WAVE_EMPTY", 3.0, (0, 0, 1)),                     # Chaotic 3D wave + severe EMG sway artifact!
            ("WRENCH_RATCHET", 4.0, (0.7, 0.2, -0.6)),          # Recovery straight out of chaotic wave!
        ]

        results_by_seg = {}
        infer_times_ms = []
        for idx, (scen, dur, axis) in enumerate(segments):
            seg_states = []
            for pkt in bench.generate_scenario(scen, dur, bolt_axis=axis):
                out = rec.step_packet(pkt.emg1, pkt.emg2, pkt.slow_frames)
                if out is not None:
                    seg_states.append(out.state)
                    infer_times_ms.append(out.infer_ms)
            results_by_seg[(idx, scen)] = seg_states

        # Zero false alarms during initial IDLE and chaotic WAVE_EMPTY
        self.assertEqual(sum(results_by_seg[(0, "IDLE")]), 0, "False trigger during initial IDLE")
        self.assertEqual(sum(results_by_seg[(4, "WAVE_EMPTY")]), 0, "False trigger during WAVE_EMPTY")

        # Fast entry (<= 0.8 s incl. 0.3 s hysteresis) from IDLE into WRENCH_THUMB_PUSH (N_tip=1!)
        thumb_tail = results_by_seg[(1, "WRENCH_THUMB_PUSH")][8:]
        self.assertTrue(all(s == STATE_WRENCH for s in thumb_tail), f"Thumb-push unstable: {thumb_tail}")

        # Slow spanner with 0.35 s re-grip pauses stays ON with ZERO flicker!
        spanner_states = results_by_seg[(2, "WRENCH_SLOW_SPANNER")]
        self.assertTrue(all(s == STATE_WRENCH for s in spanner_states), f"Slow spanner flickered: {spanner_states}")

        # Clean exit back to IDLE before WAVE_EMPTY
        self.assertEqual(results_by_seg[(3, "IDLE")][-1], STATE_IDLE, "Failed to exit back to IDLE")

        # Clean recovery even straight out of violent chaotic waving (<= 1.4 s incl. 0.3 s hysteresis)
        ratchet_tail = results_by_seg[(5, "WRENCH_RATCHET")][14:]
        self.assertTrue(all(s == STATE_WRENCH for s in ratchet_tail), f"Ratchet recovery unstable: {ratchet_tail}")

        # Real-time inference latency check (< 25 ms avg; budget is 100 ms @ 10 Hz)
        avg_ms = sum(infer_times_ms) / len(infer_times_ms)
        self.assertLess(avg_ms, 25.0, f"Inference too slow: {avg_ms:.2f} ms")


if __name__ == "__main__":
    unittest.main()
