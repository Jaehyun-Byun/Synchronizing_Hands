"""대시보드 화면(main/web/dashboard)을 허브에 붙이는 연결부.

허브의 실제 상태를 대시보드가 읽는 모양의 JSON 으로 만든다.
  GET  /api/state, /api/stream (20 Hz)
  POST /api/options, /api/sim, /api/cal/start, /api/net/probe
       /api/lab/record, /api/lab/train, /api/lab/activate, /api/lab/delete
허브 하나가 UDP 6002, 6100, 6101 과 웹을 모두 맡고, 대시보드(/)가
같은 보정, 녹화, 모델(data/)과 같은 판단을 본다.

  - 동작 그룹 설명은 hub/action_groups.json 한 곳에서만 고친다
  - 상태 모양(키)은 tests/test_07_dashboard_contract.py 가 tests/fixtures/dashboard_contract.json 과 비교한다
    대시보드 화면이 새 키를 읽게 바꾸면 이 파일과 fixture 를 같이 고친다

대시보드 버튼 → 이 허브 기능
  가상 피코 신호 켜기 · 동작 고르기  시뮬 입력으로 바꾸고 고른 동작을 계속 반복 (끄면 실기기 입력 UDP 6100)
  개인 보정                          hub.calibrate → data/calib/calib_<월일_시분>.json, 지금 보정으로 지정
  녹화 라벨 키 / 일시정지 (0)        hub.record_start · record_label → data/sessions/<시각>_대시보드.jsonl
                                     일시정지가 30초 넘으면 파일을 닫는다 (다음 라벨부터 새 파일)
  수집 데이터 초기화                 지우지 않고 사람이 녹화한 파일을 data/sessions/지운_녹화/<시각>/ 으로 옮긴다
  학습 · 실제 수집 데이터            사람이 녹화한 파일 전부로 학습 (자동으로 만든 시뮬 녹화는 뺀다). 바로 쓰지는 않는다
                                     모델 이름 끝: real = 실기기 녹화만 · sim = 가상 신호 녹화 · mixed = 섞임
  학습 · 합성 벤치마크               hub.train_bench: 새 시뮬 사람의 학습 녹화를 만들어 학습 (지금 보정·모델은 그대로)
  모델 사용 · 삭제                   hub.activate · hub.delete_model
  필터 · 문턱 · 안정화 스위치        hub.set_diag (진단용, 저장하지 않음)
  TEST 아이콘                        보조자 화면에 2초 동안 렌치 아이콘 (판단 결과가 덮어쓰지 않게 붙잡는다)
"""

from __future__ import annotations

import json
import math
import re
import socket
import statistics
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..config import DEMO_RECORD_LABELS, RECORD_LABELS
from ..engine import presets
from ..engine.calibration import normalize_value

ACTION_GROUPS_FILE = Path(__file__).resolve().parent / "action_groups.json"   # 모델 학습소 화면의 동작 그룹 설명
ROUTES = ("/api/options", "/api/sim", "/api/cal/start", "/api/net/probe",
          "/api/lab/record", "/api/lab/train", "/api/lab/activate", "/api/lab/delete")

# 대시보드 가상 동작 → 이 허브의 현실 시뮬레이터 동작
SIM_MAP = {
    "WRENCH_RATCHET": "wrench_ratchet", "WRENCH_THUMB_PUSH": "wrench_thumb", "WRENCH_SLOW_SPANNER": "wrench_spanner",
    "GRIP_STILL": "hold_still", "WAVE_EMPTY": "wave_gesture", "OTHER_TOOL_HAMMER": "hammer", "IDLE": "idle_rest",
}
SIM_BACK = {v: k for k, v in SIM_MAP.items()}
HINTS = {   # 녹화 버튼 아래 한 줄 설명
    "idle_rest": "팔을 자연스럽게 내려놓고 힘 빼기",
    "driver_turn": "드라이버 잡고 손목·팔뚝 좌우로 돌리기",
    "support_up": "손바닥을 위로 향하고 아래에서 힘주며 받히기",
    "press_down": "손바닥을 아래로 향하고 힘주며 꾹 누르기",
    "hand_0": "주먹을 꽉 쥐어 숫자 0 유지",
    "hand_1": "검지만 펴고 나머지 접어 숫자 1 유지",
    "hand_5": "다섯 손가락 전부 활짝 펴기",
    "wrench_power_ratchet": "손가락 전체로 쥐고 왕복",
    "wrench_thumb_push": "검지 중간 받침 + 엄지만 누름",
    "wrench_slow_spanner": "한 방향으로 돌리고 떼어 다시 잡기",
    "wrench_allen_key": "L자 긴 쪽을 잡고 볼트 축을 돌리기",
    "grip_static": "판 잡고 버티기 또는 목심 누르기",
    "wave_empty": "빈손으로 팔·손목 흔들기",
    "other_tool_impact": "렌치와 구분해야 할 공구 (망치·드라이버)",
    "other_twist": "렌치처럼 보이는 비틀기 (뚜껑 열기·판 옮기기)",
}
PAUSE_CLOSE_S = 30.0
CLEAR_CONFIRM = ("사람이 녹화한 파일을 모두 data/sessions/지운_녹화/<시각>/ 폴더로 옮길까요?\n"
                 "(지우지 않습니다. 되돌리려면 그 파일을 data/sessions/ 로 다시 옮기면 됩니다.)")
GENERATED_NOTE = "시뮬 학습 녹화 (step3 흉내)"     # 예전에 '시뮬 한 번에 준비'가 만든 녹화 (generated 표시가 없던 때)
_RE_LABEL = re.compile(r'"label":(?:null|"([^"]*)")')
_RE_SUB = re.compile(r'"sublabel":(?:null|"([^"]*)")')
_RE_BLOCK = re.compile(r'"block_id":(\d+)')


# ───────────────────────── 계산 도우미 ─────────────────────────

def detect_local_ip() -> str:
    """노트북의 Wi-Fi/LAN IPv4. UDP connect 는 패킷을 보내지 않고 라우팅 표만 본다."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.3)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


def pca_axis(gyro_seq: Sequence[Tuple[float, float, float]]) -> Tuple[List[float], float]:
    """최근 자이로의 주 회전축 u₁ 과 한 축 비율 R_uni (3D 손 화면용)."""
    if len(gyro_seq) < 10:
        return [0.0, 1.0, 0.0], 0.0
    arr = np.asarray(gyro_seq, dtype=np.float64)
    arr = arr - arr.mean(axis=0, keepdims=True)
    vals, vecs = np.linalg.eigh((arr.T @ arr) / len(arr))
    idx = np.argsort(vals)[::-1]
    e = [max(0.0, float(vals[i])) for i in idx]
    u1 = vecs[:, idx[0]].tolist()
    if u1[1] < -0.15 or (abs(u1[1]) <= 0.15 and u1[2] < 0):
        u1 = [-u1[0], -u1[1], -u1[2]]
    tot = sum(e)
    return [round(float(x), 3) for x in u1], float(e[0] / (tot + 1e-9)) if tot > 25.0 else 0.0


def rot_grip(f: Dict[str, float]) -> Tuple[float, float]:
    """특징 → 대시보드 '특징 공간' 좌표 (x = 회전다움, y = 쥠 세기)."""
    rot = min(1.04, max(0.0, f.get("e_rot", 0.0) * (0.35 + 0.65 * f.get("r_uni", 0.0))))
    emg = 0.5 * (f.get("emg1_rms", 0.0) + f.get("emg2_rms", 0.0))
    fsr, fmg = f.get("fsr_max", 0.0), f.get("fmg_mean", 0.0)
    grip = min(1.10, max(0.0, max(0.45 * emg + 0.35 * fmg + 0.20 * fsr, 0.48 * fsr + 0.36 * fmg)))
    return rot, grip


def scatter_points(X, y: Sequence[str], feature_names: Sequence[str], limit: int = 240) -> List[Dict[str, Any]]:
    """학습 데이터에서 '특징 공간' 산점도 점을 고르게 뽑는다 (모델 파일 meta 에 저장)."""
    idx = {n: i for i, n in enumerate(feature_names)}
    core = ("e_rot", "r_uni", "fmg_mean", "emg1_rms", "emg2_rms")
    if not set(core) <= set(idx) or not len(y):
        return []
    step = max(1, len(y) // limit)
    pts = []
    for i in range(0, len(y), step):
        row = {k: float(X[i][idx[k]]) for k in core}
        row["fsr_max"] = float(X[i][idx["fsr_max"]]) if "fsr_max" in idx else (float(X[i][idx["fmg_max"]]) if "fmg_max" in idx else row["fmg_mean"])
        rot, grip = rot_grip(row)
        pt: Dict[str, Any] = {"x": round(rot, 3), "y": round(grip, 3), "c": str(y[i])}
        if "grav_z" in idx and "emg_ratio" in idx:
            pt["gz"] = round(float(X[i][idx["grav_z"]]), 3)
            pt["gy"] = round(float(X[i][idx["grav_y"]]), 3) if "grav_y" in idx else 0.0
            pt["e1"] = round(row["emg1_rms"], 3)
            pt["e2"] = round(row["emg2_rms"], 3)
        pts.append(pt)
    return pts


def clean(o):
    """JSON 에 NaN·inf 를 넣지 않는다 (브라우저 JSON.parse 가 실패하면 대시보드가 멈춘다)."""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    return o


def dumps(obj) -> str:
    try:
        return json.dumps(obj, ensure_ascii=False, allow_nan=False)
    except ValueError:
        return json.dumps(clean(obj), ensure_ascii=False)


def dash_source(kind) -> str:
    """모델 출처 → 대시보드 표기: 'real' = 실제 수집(실기기만), 'bench' = 합성 검증(시뮬이 섞임)."""
    return "real" if kind == "live" else ("bench" if kind in ("sim", "mixed") else "unknown")


def load_action_groups() -> list:
    """모델 학습소 화면의 동작 그룹 설명 (hub/action_groups.json). 설명은 이 파일 한 곳에서만 고친다."""
    try:
        return json.loads(ACTION_GROUPS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


# ───────────────────────── 연결부 ─────────────────────────

class DashboardView:
    def __init__(self, hub) -> None:
        self.hub = hub
        self.local_ip = detect_local_ip()
        self.groups = load_action_groups()
        self.record_labels = [{"key": k, "label": lab, "sublabel": sub, "ko": ko, "hint": HINTS.get(sub, "")}
                              for k, lab, sub, ko in RECORD_LABELS]
        self.demo_record_labels = [{"key": k, "label": lab, "sublabel": sub, "ko": ko, "hint": HINTS.get(sub, "")}
                                   for k, lab, sub, ko in DEMO_RECORD_LABELS]
        self.sim_action = "WRENCH_RATCHET"
        self.sim_loop = False                  # 대시보드에서 가상 신호를 켰으면 고른 동작을 계속 반복한다
        self.sim_seed = 1
        self.live_error = ""
        self.test_icon_until = 0.0
        self.net_log: Deque[Dict[str, str]] = deque(maxlen=40)
        self.cal_view: Optional[dict] = None
        self._cal_until = 0.0
        self._cal_t0 = 0.0
        self._rec_by_dash = False              # 대시보드가 시작한 녹화 (일시정지가 길면 닫는다)
        self._paused_since: Optional[float] = None
        self._tally_file: Optional[str] = ""
        self._tally: dict = {}
        self._train_floor = 0
        self._file_stats: Dict[str, tuple] = {}
        self._ds_cache: Optional[dict] = None
        self._ds_t = 0.0
        self._models: Optional[List[dict]] = None
        self._models_t = 0.0
        self._sender = None
        self._receiver = None
        # 실기기 링크 통계
        self.pkt_times: Deque[float] = deque(maxlen=150)
        self.pkt_total = 0
        self.pkt_lost = 0
        self._last_seq: Optional[int] = None
        self._last_live = 0.0
        self._kind = "none"
        self._reset_sensor_buffers()
        hub.taps.append(self.on_packet)
        threading.Thread(target=self._listen, daemon=True).start()
        if not hub.udp:
            self.log("err", "UDP 꺼짐 (--no-udp): Pico 와 통신하지 않습니다")
        elif hub.display.error or hub.finder_error:
            self.log("err", hub.display.error or hub.finder_error)
        else:
            self.log("ok", f"허브 시작 · PC IP {self.local_ip} · UDP 6002/6100/6101 대기 중")

    # ───────── 패킷마다 (허브 잠금 안에서 불린다) ─────────

    def _reset_sensor_buffers(self) -> None:
        self.emg_env = [deque(maxlen=1000), deque(maxlen=1000)]
        self.fmg_hist = [deque(maxlen=1000) for _ in range(4)]
        self.tip_hist = [deque(maxlen=1000) for _ in range(4)]
        self.gyro_hist: Deque[Tuple[float, float, float]] = deque(maxlen=150)
        self.omega_hist: Deque[float] = deque(maxlen=1000)
        self.orient = {"roll": 0.0, "pitch": 0.0, "yaw": 0.0}
        self.grav = [0.0, 0.0, 1.0]
        self.u1 = [0.0, 1.0, 0.0]
        self.r_uni = 0.0
        self.gyro2_hist: Deque[Tuple[float, float, float]] = deque(maxlen=150)
        self.omega2_hist: Deque[float] = deque(maxlen=1000)
        self.orient2 = {"roll": 0.0, "pitch": 0.0, "yaw": 0.0}
        self.u1_2 = [0.0, 1.0, 0.0]
        self.r_uni2 = 0.0
        self.latest_raw = {"emg": [0.0, 0.0], "fmg": [0.0] * 4, "tip": [0.0] * 4}
        self.latest_norm = {"emg": [0.0, 0.0], "fmg": [0.0] * 4, "tip": [0.0] * 4}
        self.ch_recent = {k: deque(maxlen=25) for k in
                          ("emg1", "emg2", "fmg1", "fmg2", "fmg3", "fmg4", "T", "I", "M", "P", "imu", "imu2")}
        self.last_frame: Optional[dict] = None
        self.votes: Deque[dict] = deque(maxlen=5)
        self.trail: Deque[List[float]] = deque(maxlen=26)
        self.timeline: Deque[dict] = deque(maxlen=300)

    def on_packet(self, pkt, fr, kind: str) -> None:
        now = time.monotonic()
        if kind != self._kind:                 # 입력이 바뀌면 화면 버퍼를 비운다 (시뮬 값과 실기기 값이 섞이지 않게)
            self._reset_sensor_buffers()
            self._kind = kind
        if kind == "live":
            self._link_stats(pkt, now)
        c = self.hub.calib
        for ch, samples in ((0, pkt.emg1), (1, pkt.emg2)):
            dc = c.emg_dc[ch]
            for half in (samples[:10], samples[10:20]):
                self.emg_env[ch].append(math.sqrt(sum((v - dc) ** 2 for v in half) / max(1, len(half))))
            self.ch_recent[f"emg{ch + 1}"].append(1 if samples and max(samples) - min(samples) > 1 else 0)
            self.latest_raw["emg"][ch] = float(self.emg_env[ch][-1])
            self.latest_norm["emg"][ch] = normalize_value(self.latest_raw["emg"][ch], c.emg_rest[ch], c.emg_grip[ch], 20.0, 1.5)
        dt = 0.01
        bx, by, bz = c.gyro_bias
        for fr_ in pkt.slow_frames:
            fmg, tip = fr_["fmg"], fr_["tip"]
            gx, gy, gz = fr_["gyro_dps"]
            ax, ay, az = fr_["acc_g"]
            for k, key in enumerate(("T", "I", "M", "P")):
                self.fmg_hist[k].append(float(fmg[k]))
                self.tip_hist[k].append(float(tip[k]))
                self.ch_recent[f"fmg{k + 1}"].append(1 if fmg[k] > 1 else 0)
                self.ch_recent[key].append(1 if tip[k] > 1 else 0)
                self.latest_raw["fmg"][k] = float(fmg[k])
                self.latest_raw["tip"][k] = float(tip[k])
                self.latest_norm["fmg"][k] = normalize_value(float(fmg[k]), c.fmg_rest[k], c.fmg_grip[k], 35.0, 1.5)
                self.latest_norm["tip"][k] = normalize_value(float(tip[k]), c.tip_rest[k], c.tip_grip[k], 35.0, 1.5)
            self.ch_recent["imu"].append(1 if abs(ax) + abs(ay) + abs(az) + abs(gx) + abs(gy) + abs(gz) > 0.02 else 0)
            g2 = (gx - bx, gy - by, gz - bz)
            self.gyro_hist.append(g2)
            acc_roll = math.degrees(math.atan2(-ax, max(1e-4, math.hypot(ay, az))))
            acc_pitch = math.degrees(math.atan2(ay, max(1e-4, math.hypot(ax, az))))
            self.orient["roll"] = 0.96 * (self.orient["roll"] + g2[1] * dt) + 0.04 * acc_roll
            self.orient["pitch"] = 0.96 * (self.orient["pitch"] + g2[0] * dt) + 0.04 * acc_pitch
            self.orient["yaw"] = (self.orient["yaw"] + g2[2] * dt) * 0.996
            an = math.sqrt(ax * ax + ay * ay + az * az)
            if an > 0.05:
                self.grav = [0.85 * self.grav[0] + 0.15 * (ax / an),
                             0.85 * self.grav[1] + 0.15 * (ay / an),
                             0.85 * self.grav[2] + 0.15 * (az / an)]
            self.omega_hist.append(g2[0] * self.u1[0] + g2[1] * self.u1[1] + g2[2] * self.u1[2])

            ax2, ay2, az2 = fr_.get("imu2_acc_g", (0.0, 0.0, 0.0))
            gx2, gy2, gz2 = fr_.get("imu2_gyro_dps", (0.0, 0.0, 0.0))
            imu2_alive = abs(ax2) + abs(ay2) + abs(az2) + abs(gx2) + abs(gy2) + abs(gz2) > 0.02
            self.ch_recent["imu2"].append(1 if imu2_alive else 0)
            if imu2_alive:
                self.gyro2_hist.append((gx2, gy2, gz2))
                r2 = math.degrees(math.atan2(-ax2, max(1e-4, math.hypot(ay2, az2))))
                p2 = math.degrees(math.atan2(ay2, max(1e-4, math.hypot(ax2, az2))))
                self.orient2["roll"] = 0.96 * (self.orient2["roll"] + gy2 * dt) + 0.04 * r2
                self.orient2["pitch"] = 0.96 * (self.orient2["pitch"] + gx2 * dt) + 0.04 * p2
                self.orient2["yaw"] = (self.orient2["yaw"] + gz2 * dt) * 0.996
                self.omega2_hist.append(gx2 * self.u1_2[0] + gy2 * self.u1_2[1] + gz2 * self.u1_2[2])
            else:
                self.omega2_hist.append(0.0)
        if fr is not None:
            self._on_frame(fr)
        self._sim_keepalive(kind)
        self._rec_tick(now)

    def _link_stats(self, pkt, now: float) -> None:
        self._last_live = now
        self.pkt_times.append(now)
        self.pkt_total += 1
        if self._last_seq is not None:
            gap = (pkt.seq - self._last_seq) & 0xFFFF
            if 1 < gap < 200:
                self.pkt_lost += gap - 1
        self._last_seq = pkt.seq
        ip = getattr(self.hub.source, "sender", None)
        if ip and ip != self._sender:
            self._sender = ip
            self.log("ok", f"숙련자 Pico 스트림 연결됨: {ip} (UDP 6100 'W1')")

    def _on_frame(self, fr) -> None:
        self.u1, self.r_uni = pca_axis(list(self.gyro_hist))
        if len(self.gyro2_hist) >= 10:
            self.u1_2, self.r_uni2 = pca_axis(list(self.gyro2_hist))
        f = fr.features
        p_w = float(fr.hysteresis.smooth_prob)
        self.votes.append({"p": round(p_w, 2), "pass": p_w >= self.hub.cfg.hysteresis.enter_prob})
        rot, grip = rot_grip(f)
        self.trail.append([round(rot, 3), round(grip, 3)])
        if getattr(fr, "active_class", ""):
            pred = fr.active_class
        else:
            pred = "WRENCH" if fr.state == 1 else (
                fr.top_class if fr.top_class in ("IDLE", "GRIP_STILL", "WAVE_EMPTY", "OTHER_TOOL") else "IDLE")
        self.timeline.append({"pred": pred, "out": int(fr.state), "p": round(p_w, 2)})
        probs = dict(fr.probs) if fr.probs else {
            "IDLE": 1.0 - fr.raw_prob, "WRENCH": fr.raw_prob, "GRIP_STILL": 0.0, "WAVE_EMPTY": 0.0}
        self.last_frame = {
            "state": int(fr.state), "top_class": fr.top_class, "display_cls": pred,
            "multiclass": bool(getattr(fr, "active_class", "")),
            "raw_prob": round(float(fr.raw_prob), 3), "smooth_prob": round(p_w, 3),
            "probs": {k: round(float(v), 3) for k, v in probs.items()},
            "gate_passed": bool(fr.gate.passed), "gate_reason": fr.gate.reason,
            "on_cnt": int(fr.hysteresis.enter_streak), "off_cnt": int(fr.hysteresis.exit_streak),
            "infer_ms": round(float(fr.infer_ms), 2),
            "features": {k: round(float(v), 3) for k, v in f.items()},
            "has_model": self.hub.clf is not None,
        }

    def _sim_keepalive(self, kind: str) -> None:
        """가상 신호를 켠 동안 고른 동작이 끝나면 같은 동작을 이어 붙인다 (보정 중에는 쉰다)."""
        if not self.sim_loop:
            return
        src = self.hub.source
        if kind != "sim" or src is None or src.kind != "sim":
            self.sim_loop = False
            return
        if self.hub.cal is None and not src.queued():
            src.request(SIM_MAP.get(self.sim_action, "wrench_ratchet"), 6.0)

    def _rec_tick(self, now: float) -> None:
        rec = self.hub.rec
        if rec is None:
            self._rec_by_dash, self._paused_since = False, None
            return
        name = rec["path"].name
        if self._tally_file != name:
            self._tally_file, self._tally = name, {"packets": 0, "lab": {}, "sub": {}, "blocks": {}}
        t = self._tally
        t["packets"] += 1
        if rec["auto"]:
            t["lab"] = dict(rec["counts"])
        elif rec["label"]:
            lab, sub = rec["label"], rec["sub"] or rec["label"]
            t["lab"][lab] = t["lab"].get(lab, 0) + 1
            t["sub"][sub] = t["sub"].get(sub, 0) + 1
            t["blocks"].setdefault(lab, set()).add(rec["block"])
        if self._rec_by_dash and rec["label"] is None:
            if self._paused_since is None:
                self._paused_since = now
            elif now - self._paused_since > PAUSE_CLOSE_S:
                r = self.hub.record_stop()
                self._rec_by_dash, self._paused_since = False, None
                self.log("ok", f"일시정지 {PAUSE_CLOSE_S:.0f}초 → 녹화 파일을 닫았습니다 ({r.get('file')}). 다음 라벨부터 새 파일")
        else:
            self._paused_since = None

    # ───────── 허브 이벤트 (보정 진행 · 파일 변경 · 알림) ─────────

    def _listen(self) -> None:
        q = self.hub.bus.subscribe()
        while True:
            msg = q.get()
            ev, data = None, None
            for line in msg.splitlines():
                if line.startswith("event: "):
                    ev = line[7:]
                elif line.startswith("data: "):
                    try:
                        data = json.loads(line[6:])
                    except ValueError:
                        data = None
            if ev == "calib" and isinstance(data, dict):
                self._on_calib(data)
            elif ev == "files":
                self._models, self._ds_cache = None, None
            elif ev == "toast" and isinstance(data, dict):
                m = str(data.get("msg", ""))
                self.log("err" if any(w in m for w in ("끊김", "중단", "오류", "실패")) else "ok", m)
            elif ev == "train" and isinstance(data, dict) and not data.get("running"):
                self._models = None
                if data.get("error"):
                    self.log("err", f"학습 실패: {data['error']}")

    def _on_calib(self, d: dict) -> None:
        ph = d.get("phase")
        msg = d.get("msg") or (self.cal_view or {}).get("msg", "")
        now = time.monotonic()
        if ph in ("wait", "rest", "grip"):
            ph = "rest" if ph == "wait" else ph
            if not self.cal_view or self.cal_view.get("phase") != ph:
                self._cal_t0 = now
            self.cal_view = {"phase": ph, "progress": float(d.get("progress") or 0.0), "msg": msg}
            self._cal_until = 0.0
        elif ph == "done":
            self.cal_view = {"phase": "done", "progress": 1.0,
                             "msg": f"개인 보정 완료 (data/calib/{d.get('name')}.json · 지금 보정으로 지정)"}
            self._cal_until = now + 2.5
            self.log("ok", f"개인 보정 저장: data/calib/{d.get('name')}.json")
        elif ph == "error":
            self.cal_view = {"phase": "error", "progress": 0.0, "msg": msg}
            self._cal_until = now + 4.0
            self.log("err", f"개인 보정 실패: {msg}")

    def _cal(self) -> Optional[dict]:
        cv = self.cal_view
        if cv is None:
            return None
        now = time.monotonic()
        if self._cal_until and now > self._cal_until:
            self.cal_view = None
            return None
        if cv["phase"] in ("rest", "grip"):    # 진행 막대가 멈춰 보이지 않게 시간으로도 채운다 (쉼 3초 · 쥠 약 3.5초)
            el = now - self._cal_t0
            est = min(0.45, 0.45 * el / 3.0) if cv["phase"] == "rest" else min(0.99, 0.45 + 0.55 * el / 3.5)
            return dict(cv, progress=round(max(cv["progress"], est), 3))
        return cv

    def log(self, lvl: str, msg: str) -> None:
        self.net_log.append({"t": time.strftime("%H:%M:%S"), "lvl": lvl, "msg": msg})

    # ───────── 상태 (GET /api/state · /api/stream) ─────────

    def full_state(self) -> dict:
        hub = self.hub
        models = self._models_list()           # 파일 읽기는 허브 잠금 밖에서
        dataset = self._dataset()
        with hub.lock:
            now = time.monotonic()
            src = hub.source
            kind = src.kind if src is not None else "none"
            flowing = src is not None and not hub.stale and time.time() - hub.last_wall < 1.2
            source = ("live" if kind == "live" else "sim") if flowing else "idle"
            sim_on = kind == "sim"
            if sim_on:
                self.sim_seed = src.seed
            active = hub.active.get("model")
            active_fn = f"{active}.pkl" if active else None
            rec = hub.rec
            alive = source != "idle"
            hy = hub.cfg.hysteresis                # 지금 켜기·끄기 기준 (프리셋 + 설정 탭 조정 + 대시보드 스위치)
            state = {
                "ts": round(time.time(), 3),
                "source": source,
                "sim_enabled": sim_on,
                "sim_action": (SIM_BACK.get(src.current[0]) if sim_on else None) or (self.sim_action if self.sim_loop else None),
                "has_calib": bool(hub.active.get("calib")),
                "preset": hub.preset.name,
                "opts": dict(hub.diag),
                "conn": {k: (True if (k.startswith("fmg") or len(q) < 10) else sum(q) > 0) if alive else False for k, q in self.ch_recent.items()},
                "raw": {k: [round(v, 1) for v in arr] for k, arr in self.latest_raw.items()},
                "norm": {k: [round(v, 3) for v in arr] for k, arr in self.latest_norm.items()},
                "orient": {k: round(v, 1) for k, v in self.orient.items()},
                "u1": self.u1,
                "r_uni": round(self.r_uni, 3),
                "omega_now": round(float(self.omega_hist[-1]), 1) if self.omega_hist else 0.0,
                "orient2": {k: round(v, 1) for k, v in self.orient2.items()},
                "u1_2": self.u1_2,
                "r_uni2": round(self.r_uni2, 3),
                "omega2_now": round(float(self.omega2_hist[-1]), 1) if self.omega2_hist else 0.0,
                "strips": {
                    "emg1": [round(v, 1) for v in list(self.emg_env[0])[-250::2]],
                    "emg2": [round(v, 1) for v in list(self.emg_env[1])[-250::2]],
                    "fmg": [[round(v, 1) for v in list(q)[-250::2]] for q in self.fmg_hist],
                    "tip": [[round(v, 1) for v in list(q)[-250::2]] for q in self.tip_hist],
                    "omega": [round(v, 1) for v in list(self.omega_hist)[-250::2]],
                    "omega2": [round(v, 1) for v in list(self.omega2_hist)[-250::2]],
                },
                "infer": self.last_frame,
                "votes": list(self.votes),
                "trail": list(self.trail),
                "timeline": list(self.timeline)[-150:],
                "test_icon": now < self.test_icon_until,
                "net": self._net(now),
                "active_model": active_fn,
                "scatter_points": next((m["_scatter"] for m in models if m["filename"] == active_fn), []),
                "models": [dict({k: v for k, v in m.items() if k != "_scatter"}, active=m["filename"] == active_fn)
                           for m in models],
                "groups": self.groups,
                "record_labels": self.record_labels,
                "demo_record_labels": self.demo_record_labels,
                "grav": [round(v, 3) for v in self.grav],
                "recording": {"active": bool(rec and rec["label"]), "label": rec["label"] if rec else None,
                              "sublabel": rec["sub"] if rec and rec["label"] else None,
                              "block_id": rec["block"] if rec else 0},
                "dataset": dataset,
                "train": self._train_view(),
                "cal": self._cal(),
                # 아래는 허브 전용 키: 화면 문구를 이 허브의 실제 값으로 (없으면 화면이 예전 문구를 쓴다)
                "rule": {"enter_prob": hy.enter_prob, "enter_frames": hy.enter_frames,
                         "exit_prob": hy.exit_prob, "exit_frames": hy.exit_frames},
                "clear_confirm": CLEAR_CONFIRM,
            }
        return state

    def _net(self, now: float) -> dict:
        hub, d = self.hub, self.hub.display
        sender_ok = now - self._last_live < 1.2
        recv_ok = bool(d.last_seen) and time.time() - d.last_seen < 5.0
        if d.addr and d.addr[0] != self._receiver:
            self._receiver = d.addr[0]
            self.log("ok", f"보조자 Pico 연결됨: {self._receiver} (UDP 6101 HELLO)")
        rtts = list(d.rtt_hist)
        errs = [e for e in (d.error, hub.finder_error, self.live_error) if e]
        return {
            "pc_ip": self.local_ip,
            "udp_bound": bool(hub.udp and not d.error and not hub.finder_error),
            "udp_error": " · ".join(dict.fromkeys(errs)) or None,
            "sender_connected": sender_ok,
            "sender_ip": self._sender,
            "sender_rate": round(self._rate(now), 1) if sender_ok else 0.0,
            "sender_loss_pct": round(100.0 * self.pkt_lost / max(1, self.pkt_total + self.pkt_lost), 1) if sender_ok else 0.0,
            "receiver_connected": recv_ok,
            "receiver_ip": d.addr[0] if d.addr else None,
            "rtt_med": round(float(statistics.median(rtts)), 1) if rtts else None,
            "rtt_max": round(float(max(rtts)), 1) if rtts else None,
            "log": list(self.net_log),
        }

    def _rate(self, now: float) -> float:
        recent = [t for t in self.pkt_times if now - t <= 2.0]
        if len(recent) < 2:
            return 0.0
        return min(60.0, (len(recent) - 1) / max(0.2, recent[-1] - recent[0]))

    def _train_view(self) -> dict:
        t = self.hub.train_state
        if t.get("running"):
            # 합성 학습은 '녹화 만들기 → 특징 계산' 두 단계라 진행률이 0 으로 돌아간다 → 화면에서는 줄지 않게
            self._train_floor = max(self._train_floor, int(round(100 * float(t.get("progress") or 0.0))))
            return {"running": True, "pct": self._train_floor,
                    "stage": t.get("stage", ""), "error": None, "last_model": None}
        self._train_floor = 0
        if t.get("error"):
            return {"running": False, "pct": 0, "stage": "학습 실패", "error": t["error"], "last_model": None}
        rep = t.get("report")
        if rep and t.get("name"):
            return {"running": False, "pct": 100, "stage": f"학습 완료 · {t['name']}.pkl", "error": None,
                    "last_model": {"filename": f"{t['name']}.pkl", "preset": rep.get("preset"),
                                   "source": dash_source(rep.get("source")), "source_ko": rep.get("source_ko", ""),
                                   "report": clean(rep.get("report"))}}
        return {"running": False, "pct": 0, "stage": "", "error": None, "last_model": None}

    # ───────── 모델 목록 · 수집 데이터 요약 (파일에서, 캐시) ─────────

    def _models_list(self) -> List[dict]:
        now = time.monotonic()
        if self._models is not None and now - self._models_t < 5.0:
            return self._models
        out = []
        for p in sorted((self.hub.data / "models").glob("*.pkl"), key=lambda x: x.stat().st_mtime, reverse=True):
            meta: dict = {}
            js = p.with_suffix(".json")
            if js.exists():
                try:
                    meta = json.loads(js.read_text(encoding="utf-8"))
                except ValueError:
                    meta = {}
            preset = meta.get("preset") or "?"
            pr = presets.PRESETS.get(preset)
            rep = meta.get("report")
            sessions = meta.get("sessions") or []
            src_ko = meta.get("source_ko") or ("시뮬레이터 녹화" if sessions and all("_sim" in s for s in sessions) else "저장된 모델")
            out.append({
                "filename": p.name, "path": str(p), "preset": preset,
                "n_features": len(pr.features) if pr else 0,
                "classes": list((rep or {}).get("labels") or (pr.classes if pr else [])),
                "source": dash_source(meta.get("source")), "source_ko": src_ko,
                "created_at": (meta.get("created") or time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime)))[:16],
                "report": clean(rep) if rep else None,
                "_scatter": meta.get("scatter_points") or [],
            })
        self._models, self._models_t = out, now
        return out

    def _file_stat(self, p: Path) -> dict:
        mtime = p.stat().st_mtime
        hit = self._file_stats.get(p.name)
        if hit and hit[0] == mtime:
            return hit[1]
        st: dict = {"generated": False, "source": None, "packets": 0, "lab": {}, "sub": {}, "blocks": {}}
        blocks: Dict[str, set] = {}
        with p.open("r", encoding="utf-8") as fp:
            for i, line in enumerate(fp):
                if i == 0 and line.startswith('{"header"'):
                    try:
                        h = json.loads(line).get("header", {})
                    except ValueError:
                        h = {}
                    st["source"] = h.get("source")
                    st["generated"] = bool(h.get("generated")) or h.get("note") == GENERATED_NOTE
                    if st["generated"]:
                        break
                    continue
                st["packets"] += 1
                m = _RE_LABEL.search(line)
                lab = m.group(1) if m else None
                if not lab:
                    continue
                ms = _RE_SUB.search(line)
                sub = (ms.group(1) if ms else None) or lab
                mb = _RE_BLOCK.search(line)
                st["lab"][lab] = st["lab"].get(lab, 0) + 1
                st["sub"][sub] = st["sub"].get(sub, 0) + 1
                blocks.setdefault(lab, set()).add(int(mb.group(1)) if mb else 0)
        st["blocks"] = {k: len(v) for k, v in blocks.items()}
        self._file_stats[p.name] = (mtime, st)
        return st

    def user_sessions(self) -> List[str]:
        """사람이 녹화한 파일 (자동으로 만든 시뮬 녹화와 지금 녹화 중인 파일은 뺀다)."""
        open_name = self.hub.rec["path"].name if self.hub.rec is not None else None
        out = []
        for p in sorted((self.hub.data / "sessions").glob("*.jsonl"), key=lambda x: x.stat().st_mtime):
            if p.name != open_name and not self._file_stat(p)["generated"]:
                out.append(p.name)
        return out

    def _dataset(self, force: bool = False) -> dict:
        now = time.monotonic()
        if not force and self._ds_cache is not None and now - self._ds_t < 1.0:
            return self._ds_cache
        rec = self.hub.rec
        open_name = rec["path"].name if rec is not None else None
        stats = [self._file_stat(p) for p in (self.hub.data / "sessions").glob("*.jsonl") if p.name != open_name]
        stats = [s for s in stats if not s["generated"]]
        if open_name and self._tally_file == open_name:
            t = self._tally
            stats.append({"packets": t["packets"], "lab": dict(t["lab"]), "sub": dict(t["sub"]),
                          "blocks": {k: len(v) for k, v in t["blocks"].items()}})
        lab: Dict[str, int] = {}
        sub: Dict[str, int] = {}
        blocks: Dict[str, int] = {}
        for s in stats:
            for k, v in s["lab"].items():
                lab[k] = lab.get(k, 0) + v
            for k, v in s["sub"].items():
                sub[k] = sub.get(k, 0) + v
            for k, v in s["blocks"].items():
                blocks[k] = blocks.get(k, 0) + v
        n_lab = sum(lab.values())
        self._ds_cache = {
            "csv_exists": n_lab > 0, "raw_exists": bool(stats),
            "total_samples": n_lab // 5,                       # 패킷 50 Hz → 판단 10 Hz 기준 샘플 수
            "raw_packets": sum(s["packets"] for s in stats),
            "max_block": sum(blocks.values()),
            "by_sublabel": {k: v // 5 for k, v in sub.items()},
            "by_label": {k: v // 5 for k, v in lab.items()},
            "blocks_by_label": blocks,
            "files": len(stats),
        }
        self._ds_t = now
        return self._ds_cache

    # ───────── 버튼 (POST) ─────────

    def post(self, path: str, b: dict) -> dict:
        if path == "/api/options":
            return self.set_options(b)
        if path == "/api/sim":
            return self.set_sim(bool(b.get("enabled", False)), b.get("action"))
        if path == "/api/cal/start":
            return self.start_calibration()
        if path == "/api/net/probe":
            return self.probe(str(b.get("kind", "all")))
        if path == "/api/lab/record":
            return self.record(str(b.get("action", "stop")), b.get("label"), b.get("sublabel"))
        if path == "/api/lab/train":
            return self.train(str(b.get("preset", "v3")), str(b.get("source", "real")), str(b.get("tag", "")))
        if path == "/api/lab/activate":
            return self.activate(b.get("filename"))
        if path == "/api/lab/delete":
            r = self.hub.delete_model(str(b.get("filename", "")))
            self._models = None
            return r
        return {"ok": False, "error": "알 수 없는 API 경로"}

    def set_options(self, b: dict) -> dict:
        hub = self.hub
        kw = {k: bool(b[k]) for k in ("hpf", "notch", "gate", "hyst") if k in b}
        if kw:
            hub.set_diag(**kw)
        pr = b.get("preset")
        if pr in presets.PRESETS and pr != hub.preset.name and (hub.clf is None or hub.clf.preset == pr):
            hub.activate(preset_name=pr)
        return {"ok": True, "opts": dict(hub.diag), "preset": hub.preset.name}

    def set_sim(self, enabled: bool, action: Optional[str]) -> dict:
        hub = self.hub
        if action in SIM_MAP:
            self.sim_action = action
        if enabled:
            src = hub.source
            if src is None or src.kind != "sim":
                r = hub.set_source("sim", seed=self.sim_seed)
                if not r.get("ok"):
                    return r
                src = hub.source
            self.sim_loop = True
            src.clear_requests()
            src.request(SIM_MAP[self.sim_action], 6.0, cut=True)
            self.log("ok", f"가상 테스트 신호 · {self.sim_action} (main 현실 시뮬레이터 사람 {src.seed})")
        else:
            self.sim_loop = False
            if hub.source is not None and hub.source.kind == "sim":
                r = hub.set_source("live")
                if r.get("ok"):
                    self.live_error = ""
                    self.log("ok", "가상 테스트 신호 끔 → 실제 Pico 연결 대기 (UDP 6100)")
                else:
                    self.live_error = r.get("error", "")
                    self.log("err", f"실기기 입력을 열지 못했습니다: {self.live_error}")
        on = hub.source is not None and hub.source.kind == "sim"
        return {"ok": True, "sim_enabled": on, "sim_action": self.sim_action}

    def start_calibration(self) -> dict:
        hub = self.hub
        if hub.source is None or time.time() - hub.last_wall > 1.2:
            return {"ok": False, "error": "숙련자 Pico가 연결되어 있지 않아 개인 보정을 실행할 수 없습니다."}
        r = hub.calibrate("")
        if r.get("ok"):
            self._cal_t0 = time.monotonic()
            sim = (hub.cal or {}).get("mode") == "sim"
            r["msg"] = f"개인 보정 시작: 3초 힘 빼기 → {'3.6초 꽉 쥐기 (시뮬 사람)' if sim else '3초 꽉 쥐기'}"
            self.log("ok", f"{r['msg']} · {r.get('name')}")
        return r

    def probe(self, kind: str) -> dict:
        hub = self.hub
        now = time.monotonic()
        self.local_ip = detect_local_ip()
        sender_ok = now - self._last_live < 1.2
        if kind in ("discover", "all"):
            if hub.finder_error:
                self.log("err", f"UDP 6002 탐색 불가: {hub.finder_error}")
            else:
                self.log("ok", f"UDP 6002 SH? 탐색 응답기 가동 중 (PC {self.local_ip})")
                if sender_ok:
                    self.log("ok", f"숙련자 Pico 응답 확인: {self._sender}")
                else:
                    self.log("err", "숙련자 Pico 미발견 · Pico 전원 및 같은 2.4 GHz Wi-Fi 확인")
        if kind in ("w1", "all"):
            if sender_ok:
                self.log("ok", f"UDP 6100 'W1' 수신 정상 ({self._sender} · {self._rate(now):.1f} pkt/s)")
            elif hub.source is None or hub.source.kind != "live":
                self.log("err", "지금 입력이 실기기가 아닙니다 (가상 신호를 끄면 UDP 6100 을 엽니다)")
            else:
                self.log("err", "UDP 6100 수신 패킷 없음 (최근 1초 0 pkt/s · 방화벽 UDP 6100 허용 확인)")
        if kind in ("ping", "test", "all"):
            self.test_icon_until = now + 2.0
            r = hub.display_test(1, hold_s=2.0)
            if r.get("ok"):
                self.log("ok", f"UDP 6101 → {hub.display.addr[0]} 'WR' TEST (렌치 아이콘 2초) 송신 완료")
            else:
                self.log("err", hub.display.error or "보조자 Pico HELLO 미수신 → 'WR' 테스트 패킷을 보낼 대상 IP가 없습니다")
        return {"ok": True, "net": self._net(now)}

    def record(self, action: str, label: Optional[str], sub: Optional[str]) -> dict:
        hub = self.hub
        if action == "clear":
            return self.clear_recordings()
        if action == "clear_label":
            return self.clear_label_recordings(str(label or ""))
        if action == "stop":
            if hub.rec is not None and hub.rec["label"] is not None:
                hub.record_label(None)
            return {"ok": True, "recording": False, "dataset": self._dataset(force=True)}
        if action == "start":
            if hub.source is None or time.time() - hub.last_wall > 1.2:
                return {"ok": False, "error": "숙련자 Pico가 연결되어 있지 않습니다. Pico를 연결해 실제 신호를 받거나, "
                                              "테스트 목적인 경우에만 가상 신호 모드를 켜세요."}
            if not label:
                return {"ok": False, "error": "수집할 동작 라벨을 선택하세요."}
            if hub.rec is None:
                r = hub.record_start("대시보드")
                if not r.get("ok"):
                    return r
                self._rec_by_dash = True
                self.log("ok", f"녹화 시작: data/sessions/{r['file']}")
            hub.record_label(label, sub or label)
            rec = hub.rec
            return {"ok": True, "recording": True, "label": label, "sublabel": sub or label,
                    "block_id": rec["block"] if rec else 0}
        return {"ok": False, "error": f"알 수 없는 녹화 명령: {action}"}

    def clear_recordings(self) -> dict:
        """'수집 데이터 초기화': 사람이 녹화한 파일을 지우지 않고 data/sessions/지운_녹화/<시각>/ 으로 옮긴다.
        되돌리려면 그 폴더의 파일을 data/sessions/ 로 다시 옮기면 된다. 시뮬 자동 녹화는 그대로 둔다."""
        hub = self.hub
        if hub.rec is not None:
            if not self._rec_by_dash:
                return {"ok": False, "error": "다른 녹화가 진행 중입니다. 그 녹화를 먼저 끝내세요."}
            hub.record_stop()
            self._rec_by_dash, self._paused_since = False, None
        names = self.user_sessions()
        if not names:
            return {"ok": True, "moved": 0, "dataset": self._dataset(force=True)}
        dest = hub.data / "sessions" / "지운_녹화" / time.strftime("%Y%m%d_%H%M%S")
        dest.mkdir(parents=True, exist_ok=True)
        for n in names:
            (hub.data / "sessions" / n).replace(dest / n)
            self._file_stats.pop(n, None)
        self._tally_file = None
        rel = dest.relative_to(hub.data).as_posix()
        self.log("ok", f"수집 데이터 초기화: 녹화 {len(names)}개를 data/{rel}/ 로 옮김 (지우지 않음 · 되돌리려면 sessions/ 로 다시 옮기기)")
        hub.bus.publish("files", {})
        return {"ok": True, "moved": len(names), "folder": f"data/{rel}", "dataset": self._dataset(force=True)}

    def clear_label_recordings(self, target_label: str) -> dict:
        """특정 1개 동작 라벨만 깔끔하게 비워서 그 동작만 편하게 다시 녹화할 수 있게 한다."""
        if not target_label:
            return {"ok": False, "error": "초기화할 동작 라벨이 없습니다."}
        hub = self.hub
        if hub.rec is not None:
            if hub.rec["label"] is not None:
                hub.record_label(None)
            if self._rec_by_dash:
                hub.record_stop()
                self._rec_by_dash, self._paused_since = False, None
        names = self.user_sessions()
        cleared = 0
        for n in names:
            p = hub.data / "sessions" / n
            lines = p.read_text(encoding="utf-8").splitlines()
            changed = False
            out_lines = []
            for idx, ln in enumerate(lines):
                if idx == 0 and ln.startswith('{"header"'):
                    out_lines.append(ln)
                    continue
                if f'"label":"{target_label}"' in ln or f'"label": "{target_label}"' in ln:
                    try:
                        obj = json.loads(ln)
                        if obj.get("label") == target_label:
                            obj["label"] = None
                            obj["sublabel"] = None
                            obj["block_id"] = 0
                            ln = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
                            changed = True
                            cleared += 1
                    except ValueError:
                        pass
                out_lines.append(ln)
            if changed:
                p.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
                self._file_stats.pop(n, None)
        self._tally_file = None
        self.log("ok", f"'{target_label}' 동작 녹화만 초기화 ({cleared // 5}샘플 제거 · 다른 동작은 유지됨)")
        return {"ok": True, "label": target_label, "cleared_samples": cleared // 5, "dataset": self._dataset(force=True)}

    def train(self, preset: str, source: str, tag: str) -> dict:
        hub = self.hub
        if preset not in presets.PRESETS:
            return {"ok": False, "error": f"지원하지 않는 프리셋: {preset}"}
        safe = "".join(c for c in tag if c.isalnum() or c in "-_")[:18]
        stamp = time.strftime("%Y%m%d_%H%M%S")
        if source == "bench":
            r = hub.train_bench(preset, tag=f"rf_wrench_{preset}_{safe}_{stamp}" if safe else "")
            if r.get("ok"):
                self.log("ok", f"합성 벤치마크 학습 시작 (시뮬 사람 {r.get('seed')}, 지금 보정·모델은 그대로)")
            return r
        if hub.rec is not None:
            if hub.rec["label"] is not None:
                return {"ok": False, "error": "녹화 중에는 학습할 수 없습니다. 일시정지(0) 후 다시 누르세요."}
            hub.record_stop()                  # 일시정지 중인 파일을 닫아 학습에 넣는다
            self._rec_by_dash = False
        ds = self._dataset(force=True)
        pr_obj = presets.PRESETS[preset]
        if preset == "demo7":
            valid_cls = {k: v for k, v in ds["by_label"].items() if k in pr_obj.classes and v >= 10}
            if len(valid_cls) < 2:
                return {"ok": False, "error": f"최소 2가지 이상의 시연 동작을 각각 2초(10샘플) 이상 녹화하세요 (현재 충족: {len(valid_cls)}개)."}
            files = self.user_sessions()
            kinds = {self._file_stat(hub.data / "sessions" / f)["source"] for f in files}
            kind = "real" if kinds == {"live"} else ("sim" if kinds == {"sim"} else "mixed")
            r = hub.train(files, f"rf_demo7_{safe or kind}_{stamp}", "demo7", activate=True)
            if r.get("ok"):
                self.log("ok", f"7동작 시연 모델 학습 시작 ({len(valid_cls)}개 동작 · 완료 즉시 자동 적용)")
            return r
        if ds["total_samples"] < 40 or ds["by_label"].get("WRENCH", 0) < 15:
            return {"ok": False, "error": f"실제 수집 데이터가 부족합니다 (현재 총 {ds['total_samples']}샘플, "
                                          f"WRENCH {ds['by_label'].get('WRENCH', 0)}샘플). 먼저 각 동작을 녹화하거나 "
                                          f"'합성 벤치마크 검증 학습'을 사용하세요."}
        files = self.user_sessions()
        kinds = {self._file_stat(hub.data / "sessions" / f)["source"] for f in files}
        kind = "real" if kinds == {"live"} else ("sim" if kinds == {"sim"} else "mixed")   # 가상 신호로 녹화했으면 sim
        r = hub.train(files, f"rf_wrench_{preset}_{safe or kind}_{stamp}", preset, activate=False)
        if r.get("ok"):
            self.log("ok", f"학습 시작: 녹화 {len(files)}개 · {preset}")
        return r

    def activate(self, filename) -> dict:
        hub = self.hub
        if not filename:
            hub.activate(model="")
            self._models = None
            return {"ok": True, "active": None}
        stem = Path(str(filename)).stem
        if not (hub.data / "models" / f"{stem}.pkl").exists():
            return {"ok": False, "error": f"모델 파일이 없습니다: {filename}"}
        try:
            hub.activate(model=stem)
        except Exception as e:   # 손상된 파일 등
            return {"ok": False, "error": f"모델을 읽지 못했습니다: {e}"}
        self._models = None
        return {"ok": True, "active": f"{stem}.pkl", "preset": hub.preset.name}
