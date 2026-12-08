"""Synchronizing Hands · 실시간 UDP 허브 & 그룹 B(렌치) 실제 학습 백엔드.

실행 (저장소 루트에서):
    uv run python dashboard/hub.py

핵심 원칙:
  1. 기본 상태는 100% 실제 연결 기준이다. Pico가 연결되지 않으면 모든 센서가 미연결(빨간색),
     신호 0, 학습된 .pkl 파일이 없으면 '학습된 모델 없음'으로 정직하게 표시한다.
  2. Hands_WRENCH 패키지를 그대로 import 하여(수정 없음) 실제 UDP 6002/6100/6101 통신,
     v2/v3 특징 추출, 1차 물리 문턱, scikit-learn Random Forest 학습·평가·.pkl 저장 및
     실시간 추론을 수행한다.
  3. 가상 테스트 피드는 사용자가 화면에서 명시적으로 켤 때만 동작한다.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import queue
import socket
import statistics
import sys
import threading
import time
import traceback
from collections import Counter, deque
from dataclasses import replace
from datetime import datetime
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import numpy as np

# 저장소 루트를 sys.path에 추가 (python dashboard/hub.py 로 바로 실행 가능)
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from Hands_WRENCH.config import FEATURE_NAMES, FEATURE_NAMES_V3, NetworkConfig, WrenchConfig
from Hands_WRENCH.engine import presets as hw_presets
from Hands_WRENCH.engine.calibration import (
    CalibrationProfile,
    compute_calibration,
    load_calibration,
    normalize_value,
    save_calibration,
)
from Hands_WRENCH.engine.features import DualWindowExtractor
from Hands_WRENCH.engine.model import WrenchClassifier, guard_mask
from Hands_WRENCH.engine.motion import extract_kinematics_features
from Hands_WRENCH.engine.recognizer import InferenceFrame, WrenchRecognizer
from Hands_WRENCH.link.packets import SensorPacket, pack_result_packet
from Hands_WRENCH.link.recording import PacketRecorder, PacketReplayer
from Hands_WRENCH.link.udp import UdpBridge
from Hands_WRENCH.sim.synthetic_bench import SyntheticBench

WEB_DIR = Path(__file__).resolve().parent / "web"
DATA_DIR = REPO_ROOT / "Hands_WRENCH" / "data"
CALIB_PATH = DATA_DIR / "calib.json"
CSV_PATH = DATA_DIR / "dataset.csv"
RAW_PATH = DATA_DIR / "raw_session.jsonl"


# ───────────────────────── 실제 동작 그룹 정의 (피그마 + Hands_WRENCH 기준) ─────────────────────────

ACTION_GROUPS = [
    {
        "id": "A",
        "name": "그룹 A · 정적 파지 · 지지 · 사인",
        "window": "0.25 s 단기창",
        "sensors": "손끝 FSR 4ch · 팔뚝 FMG 4ch · EMG 2ch",
        "status": "planned",
        "status_ko": "2단계 연동 예정",
        "summary": "회전 없이 손끝 압력 분포와 팔뚝 지지 패턴만으로 즉각(0.25초) 구분하는 정적 동작 묶음",
        "actions": [
            {"id": "IDLE", "ko": "쉬기", "desc": "힘 빼고 대기 (모든 센서 기준선)"},
            {"id": "GRIP_STILL", "ko": "잡기 · 판 잡고 버티기", "desc": "부품·판을 전체 손가락으로 쥐고 고정"},
            {"id": "SUPPORT", "ko": "받치기", "desc": "아래에서 판을 받치고 정지 (한쪽 면 압력 집중)"},
            {"id": "PRESS_DOWEL", "ko": "목심 · 나사 누르기", "desc": "검지 또는 엄지 단일 손끝으로 세게 누르기"},
            {"id": "OK_SIGN", "ko": "OK 사인", "desc": "엄지·검지 끝 맞잡기 확인 신호 (L1 규칙)"},
        ],
    },
    {
        "id": "B",
        "name": "그룹 B · 동적 회전 · 조이기 공구",
        "window": "0.25 s + 1.50 s 이중창",
        "sensors": "IMU 3D PCA(u₁·R_uni·회전반경) + FSR/FMG/EMG 파지 융합",
        "status": "active",
        "status_ko": "실제 학습 · 연동 활성",
        "summary": "한 축을 중심으로 왕복·반복 회전하는 공구 조작을 3D 회전 불변 특징과 물리 게이트로 정밀 분류",
        "actions": [
            {"id": "WRENCH", "ko": "렌치돌리기 (라쳇 · 스패너 · 엄지밀기 · 육각렌치)", "desc": "4가지 실제 파지 변형 통합 인식 · 현재 학습 연동 대상"},
            {"id": "SCREWDRIVER", "ko": "드라이버 돌리기", "desc": "팔뚝 축 제자리 비틀기 (회전 반경 2~4 cm, 렌치와 물리 분리)"},
        ],
    },
    {
        "id": "C",
        "name": "그룹 C · 이동 · 들어올림 · 충격 공구",
        "window": "0.50 s ~ 1.00 s 가속도·중력창",
        "sensors": "IMU 선형 가속도·중력 벡터 + 팔뚝 EMG/FMG",
        "status": "planned",
        "status_ko": "3단계 연동 예정",
        "summary": "수직 이동·고충격 스윙 등 회전이 아닌 선형 가속도와 충격 피크가 핵심인 동작 묶음",
        "actions": [
            {"id": "LIFT", "ko": "들기 · 판 들어 옮기기", "desc": "부품·판을 쥐고 위로 들어 올려 이동"},
            {"id": "HAMMER", "ko": "고무망치 두드리기", "desc": "팔꿈치 축 스윙 + 내려칠 때 충격 가속도 피크"},
            {"id": "WAVE_EMPTY", "ko": "빈손 흔듦 · 손 뻗기", "desc": "파지 없이 팔·손목을 움직이는 비작업 동작"},
        ],
    },
]

# 그룹 B (렌치) 실제 수집 라벨 정의 (step3_collect_dataset.py 와 100% 호환)
WRENCH_RECORD_LABELS = [
    {"key": "1", "label": "IDLE", "sublabel": "idle_rest", "ko": "쉬기", "hint": "책상에 손 내려놓고 힘 빼기"},
    {"key": "2", "label": "WRENCH", "sublabel": "wrench_power_ratchet", "ko": "렌치 · 라쳇/파워그립", "hint": "손가락 전체로 쥐고 왕복"},
    {"key": "3", "label": "WRENCH", "sublabel": "wrench_thumb_push", "ko": "렌치 · 엄지밀기", "hint": "검지 중간 받침 + 엄지만 누름 (N_tip=1)"},
    {"key": "4", "label": "WRENCH", "sublabel": "wrench_slow_spanner", "ko": "렌치 · 느린 스패너/육각", "hint": "천천히 당기고 떼어 재파지"},
    {"key": "5", "label": "GRIP_STILL", "sublabel": "grip_static", "ko": "잡기 · 버티기/누르기", "hint": "판 잡고 버티기 또는 목심 누르기"},
    {"key": "6", "label": "WAVE_EMPTY", "sublabel": "wave_empty", "ko": "빈손 흔듦", "hint": "빈손으로 팔·손목 흔들기"},
    {"key": "7", "label": "OTHER_TOOL", "sublabel": "other_tool_impact", "ko": "기타 공구 (드라이버·망치)", "hint": "렌치와 구분해야 할 공구"},
]


def detect_local_ip() -> str:
    """노트북의 실제 LAN/Wi-Fi IPv4 주소를 OS 라우팅 테이블에서 읽는다."""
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


def _pca_axis(gyro_seq: List[Tuple[float, float, float]]) -> Tuple[List[float], float]:
    """3×3 공분산 제1 고유벡터(주 회전축 u₁)와 단축성 R_uni."""
    if len(gyro_seq) < 10:
        return [0.0, 1.0, 0.0], 0.0
    arr = np.asarray(gyro_seq, dtype=np.float64)
    arr = arr - arr.mean(axis=0, keepdims=True)
    cov = (arr.T @ arr) / len(arr)
    vals, vecs = np.linalg.eigh(cov)
    idx = np.argsort(vals)[::-1]
    e0, e1, e2 = max(0.0, float(vals[idx[0]])), max(0.0, float(vals[idx[1]])), max(0.0, float(vals[idx[2]]))
    u1 = vecs[:, idx[0]].tolist()
    if u1[1] < -0.15 or (abs(u1[1]) <= 0.15 and u1[2] < 0):
        u1 = [-u1[0], -u1[1], -u1[2]]
    tot = e0 + e1 + e2
    return [round(float(x), 3) for x in u1], float(e0 / (tot + 1e-9)) if tot > 25.0 else 0.0


def _sample_scatter_points(
    X: np.ndarray, y: List[str], feature_names: Tuple[str, ...], limit: int = 240
) -> List[Dict[str, Any]]:
    """실제 학습 데이터에서 2D Feature Space 산점도용 (rot_score, grip_score, label) 샘플을 뽑는다."""
    idx_map = {name: i for i, name in enumerate(feature_names)}
    if not {"e_rot", "r_uni", "fsr_max", "fmg_mean", "emg1_rms", "emg2_rms"}.issubset(idx_map):
        return []
    n = len(y)
    step = max(1, n // limit)
    pts: List[Dict[str, Any]] = []
    for i in range(0, n, step):
        row = X[i]
        e_rot = float(row[idx_map["e_rot"]])
        r_uni = float(row[idx_map["r_uni"]])
        fsr_m = float(row[idx_map["fsr_max"]])
        fmg_m = float(row[idx_map["fmg_mean"]])
        e1 = float(row[idx_map["emg1_rms"]])
        e2 = float(row[idx_map["emg2_rms"]])
        rot_x = min(1.04, max(0.0, e_rot * (0.35 + 0.65 * r_uni)))
        grip_y = min(1.10, max(0.0, max(0.45 * 0.5 * (e1 + e2) + 0.35 * fmg_m + 0.20 * fsr_m, 0.48 * fsr_m + 0.36 * fmg_m)))
        pts.append({"x": round(rot_x, 3), "y": round(grip_y, 3), "c": str(y[i])})
    return pts


def _report_to_clean_dict(report: Any) -> Optional[dict]:
    if report is None:
        return None
    d = report.to_dict() if hasattr(report, "to_dict") else dict(report)
    if isinstance(d.get("lda_accuracy"), float) and math.isnan(d["lda_accuracy"]):
        d["lda_accuracy"] = None
    return d


# ───────────────────────── 중앙 허브 상태 & 실시간 루프 ─────────────────────────

class DashboardHub:
    def __init__(self, udp_enabled: bool = True) -> None:
        self.lock = threading.RLock()
        self.running = True
        self.local_ip = detect_local_ip()
        self.net_cfg = NetworkConfig()
        self.udp_error: Optional[str] = None
        self.bridge: Optional[UdpBridge] = None

        if udp_enabled:
            try:
                self.bridge = UdpBridge(self.net_cfg, enable_result_port=True)
            except OSError as exc:
                self.udp_error = f"UDP 포트 바인딩 실패 ({exc}). 다른 step 스크립트가 6002/6100/6101을 점유 중인지 확인하세요."

        # 보정 프로필 (실제 calib.json이 있으면 로드, 없으면 기본값)
        self.has_calib_file = CALIB_PATH.exists()
        self.calib: CalibrationProfile = load_calibration(CALIB_PATH) if self.has_calib_file else CalibrationProfile()

        # 실행 옵션 (필터/게이트/히스테리시스)
        self.preset_name: str = hw_presets.DEFAULT_PRESET  # "v3"
        self.opts: Dict[str, Any] = {"hpf": True, "notch": True, "gate": True, "hyst": True}
        self.active_model_file: Optional[str] = None
        self.active_classifier: Optional[WrenchClassifier] = None
        self.active_scatter: List[Dict[str, Any]] = []
        self.recognizer: WrenchRecognizer = self._build_recognizer()

        # 데이터 소스: 기본값 = "live" (아무것도 연결 안 됐으면 100% 미연결/0!)
        self.sim_enabled: bool = False
        self.sim_action: str = "WRENCH_RATCHET"
        self._sim_bench = SyntheticBench(seed=77)
        self._sim_queue: Deque[SensorPacket] = deque()

        # 네트워크/패킷 실측 통계
        self.sender_ip: Optional[str] = None
        self.receiver_ip: Optional[str] = None
        self.last_pkt_ts: float = 0.0
        self.last_recv_ts: float = 0.0
        self.pkt_times: Deque[float] = deque(maxlen=150)
        self.pkt_total: int = 0
        self.pkt_lost: int = 0
        self._last_seq: Optional[int] = None
        self.rtts_ms: Deque[float] = deque(maxlen=60)
        self.test_icon_until: float = 0.0
        self.net_log: Deque[Dict[str, str]] = deque(maxlen=40)

        # 센서 실시간 버퍼 (최근 10초 @ 100 Hz = 1000 샘플)
        self.emg_env: List[Deque[float]] = [deque(maxlen=1000), deque(maxlen=1000)]
        self.fmg_hist: List[Deque[float]] = [deque(maxlen=1000) for _ in range(4)]
        self.tip_hist: List[Deque[float]] = [deque(maxlen=1000) for _ in range(4)]
        self.gyro_hist: List[Deque[Tuple[float, float, float]]] = deque(maxlen=150)
        self.omega_hist: Deque[float] = deque(maxlen=1000)
        self.orient = {"roll": 0.0, "pitch": 0.0, "yaw": 0.0}
        self.u1: List[float] = [0.0, 1.0, 0.0]
        self.r_uni: float = 0.0
        self.latest_raw = {"emg": [0.0, 0.0], "fmg": [0.0, 0.0, 0.0, 0.0], "tip": [0.0, 0.0, 0.0, 0.0]}
        self.latest_norm = {"emg": [0.0, 0.0], "fmg": [0.0, 0.0, 0.0, 0.0], "tip": [0.0, 0.0, 0.0, 0.0]}

        # 채널별 연결 자동 감지 (최근 20프레임 기반)
        self._ch_recent = {
            "emg1": deque(maxlen=25), "emg2": deque(maxlen=25),
            "fmg1": deque(maxlen=25), "fmg2": deque(maxlen=25), "fmg3": deque(maxlen=25), "fmg4": deque(maxlen=25),
            "T": deque(maxlen=25), "I": deque(maxlen=25), "M": deque(maxlen=25), "P": deque(maxlen=25),
            "imu": deque(maxlen=25),
        }

        # 추론 최신 결과 & 30초 이력
        self.last_frame: Optional[Dict[str, Any]] = None
        self.votes: Deque[Dict[str, Any]] = deque(maxlen=5)
        self.trail: Deque[List[float]] = deque(maxlen=26)
        self.timeline: Deque[Dict[str, Any]] = deque(maxlen=300)  # 30초 @ 10Hz

        # 녹화(실제 데이터 수집) 상태
        self.rec_active: bool = False
        self.rec_label: Optional[str] = None
        self.rec_sublabel: Optional[str] = None
        self.rec_block_id: int = 0
        self._recorder: Optional[PacketRecorder] = None
        self.dataset_summary: Dict[str, Any] = self._scan_dataset()

        # 개인 보정 진행 상태
        self.cal_state: Optional[Dict[str, Any]] = None

        # 학습 작업 상태
        self.train_job: Dict[str, Any] = {"running": False, "pct": 0, "stage": "", "error": None, "last_model": None}

        # 저장된 실제 .pkl 모델 목록 스캔 (있으면 자동 로드하지 않고 목록만 표시 or 가장 최근 모델 유지?
        # -> 정직하게: 실제 .pkl이 디스크에 있으면 로드 가능 목록에 표시, 처음 디스크가 비어 있으면 active=None!)
        self.models_cache: List[Dict[str, Any]] = []
        self.refresh_models()

        # SSE 구독자 큐
        self._sse_clients: List[queue.Queue] = []

        if self.udp_error:
            self._add_net_log("err", self.udp_error)
        else:
            self._add_net_log("ok", f"허브 시작 · PC IP {self.local_ip} · UDP 6002/6100/6101 대기 중")

        self._worker = threading.Thread(target=self._run_loop, daemon=True)
        self._worker.start()

    # ── 내부 헬퍼 ──

    def _add_net_log(self, level: str, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.net_log.append({"t": ts, "lvl": level, "msg": msg})

    def _build_recognizer(self) -> WrenchRecognizer:
        preset = hw_presets.get(self.preset_name)
        cfg = preset.config
        gate_cfg = replace(cfg.gate, enabled=bool(self.opts["gate"]))
        if not self.opts["hyst"]:
            hyst_cfg = replace(cfg.hysteresis, enter_prob=0.55, enter_frames=1, exit_prob=0.55, exit_frames=1, ema_alpha=1.0)
        else:
            hyst_cfg = cfg.hysteresis
        emg_cfg = cfg.emg_filter
        if not self.opts["hpf"]:
            emg_cfg = replace(emg_cfg, highpass_hz=0.5)
        if not self.opts["notch"]:
            emg_cfg = replace(emg_cfg, notch_q=1000.0)
        cfg2 = replace(cfg, gate=gate_cfg, hysteresis=hyst_cfg, emg_filter=emg_cfg)
        return WrenchRecognizer(calib=self.calib, classifier=self.active_classifier, cfg=cfg2)

    def _scan_dataset(self) -> Dict[str, Any]:
        counts: Counter = Counter()
        by_label: Counter = Counter()
        blocks_by_label: Dict[str, set] = {}
        max_block = 0
        total = 0
        if CSV_PATH.exists():
            try:
                with CSV_PATH.open("r", encoding="utf-8", newline="") as fp:
                    for row in csv.DictReader(fp):
                        lbl = row.get("label", "")
                        sub = row.get("sublabel") or lbl
                        if not lbl:
                            continue
                        counts[sub] += 1
                        by_label[lbl] += 1
                        total += 1
                        try:
                            bid = int(row.get("block_id", 0))
                            max_block = max(max_block, bid)
                            blocks_by_label.setdefault(lbl, set()).add(bid)
                        except ValueError:
                            pass
            except OSError:
                pass
        raw_lines = 0
        if RAW_PATH.exists():
            try:
                with RAW_PATH.open("r", encoding="utf-8") as fp:
                    raw_lines = sum(1 for _ in fp)
            except OSError:
                pass
        self.rec_block_id = max(self.rec_block_id, max_block)
        return {
            "csv_exists": CSV_PATH.exists(),
            "raw_exists": RAW_PATH.exists(),
            "total_samples": total,
            "raw_packets": raw_lines,
            "max_block": max_block,
            "by_sublabel": dict(counts),
            "by_label": dict(by_label),
            "blocks_by_label": {k: len(v) for k, v in blocks_by_label.items()},
        }

    def refresh_models(self) -> List[Dict[str, Any]]:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        found: List[Dict[str, Any]] = []
        for p in sorted(DATA_DIR.glob("*.pkl"), key=lambda x: x.stat().st_mtime, reverse=True):
            try:
                clf = WrenchClassifier.load(p)
                rep = _report_to_clean_dict(clf.report)
                meta = clf.meta or {}
                found.append({
                    "filename": p.name,
                    "path": str(p),
                    "preset": clf.preset or "v2",
                    "n_features": len(clf.feature_names),
                    "classes": list(clf.classes),
                    "source": meta.get("source", "unknown"),
                    "source_ko": meta.get("source_ko", "저장된 모델"),
                    "created_at": meta.get("created_at") or datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                    "report": rep,
                    "active": p.name == self.active_model_file,
                })
            except Exception as exc:
                found.append({
                    "filename": p.name,
                    "path": str(p),
                    "preset": "?",
                    "n_features": 0,
                    "classes": [],
                    "source": "error",
                    "source_ko": f"로드 오류: {exc}",
                    "created_at": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                    "report": None,
                    "active": False,
                })
        with self.lock:
            self.models_cache = found
        return found

    def activate_model(self, filename: Optional[str]) -> Dict[str, Any]:
        with self.lock:
            if not filename:
                self.active_model_file = None
                self.active_classifier = None
                self.active_scatter = []
                self.recognizer = self._build_recognizer()
                self.refresh_models()
                return {"ok": True, "active": None}
            path = DATA_DIR / Path(filename).name
            if not path.exists():
                return {"ok": False, "error": f"모델 파일이 없습니다: {filename}"}
            clf = WrenchClassifier.load(path)
            self.active_classifier = clf
            self.active_model_file = path.name
            self.preset_name = clf.preset if clf.preset in hw_presets.PRESETS else hw_presets.DEFAULT_PRESET
            self.active_scatter = list((clf.meta or {}).get("scatter_points", []))
            self.recognizer = self._build_recognizer()
            self.refresh_models()
            return {"ok": True, "active": path.name, "preset": self.preset_name}

    def delete_model(self, filename: str) -> Dict[str, Any]:
        with self.lock:
            path = DATA_DIR / Path(filename).name
            if not path.exists():
                return {"ok": False, "error": "파일이 없습니다"}
            if self.active_model_file == path.name:
                self.active_model_file = None
                self.active_classifier = None
                self.active_scatter = []
                self.recognizer = self._build_recognizer()
            path.unlink()
            self.refresh_models()
            return {"ok": True}

    def set_options(self, data: Dict[str, Any]) -> Dict[str, Any]:
        with self.lock:
            for k in ("hpf", "notch", "gate", "hyst"):
                if k in data:
                    self.opts[k] = bool(data[k])
            if "preset" in data and data["preset"] in hw_presets.PRESETS:
                if self.active_classifier is None or self.active_classifier.preset == data["preset"]:
                    self.preset_name = data["preset"]
            self.recognizer = self._build_recognizer()
            return {"ok": True, "opts": dict(self.opts), "preset": self.preset_name}

    def set_sim_mode(self, enabled: bool, action: Optional[str] = None) -> Dict[str, Any]:
        with self.lock:
            self.sim_enabled = bool(enabled)
            if action:
                self.sim_action = str(action)
            self._sim_queue.clear()
            if not self.sim_enabled:
                self._clear_live_buffers()
                self._add_net_log("ok", "가상 테스트 모드 해제 → 실제 Pico 연결 대기 상태로 복귀")
            else:
                self._add_net_log("ok", f"가상 테스트 모드 켜짐 (Hands_WRENCH SyntheticBench · {self.sim_action})")
            return {"ok": True, "sim_enabled": self.sim_enabled, "sim_action": self.sim_action}

    def _clear_live_buffers(self) -> None:
        self.recognizer.reset()
        self.last_frame = None
        self.votes.clear()
        self.trail.clear()
        for q in self.emg_env + self.fmg_hist + self.tip_hist:
            q.clear()
        self.omega_hist.clear()
        self.gyro_hist.clear()
        for q in self._ch_recent.values():
            q.clear()
        self.latest_raw = {"emg": [0.0, 0.0], "fmg": [0.0, 0.0, 0.0, 0.0], "tip": [0.0, 0.0, 0.0, 0.0]}
        self.latest_norm = {"emg": [0.0, 0.0], "fmg": [0.0, 0.0, 0.0, 0.0], "tip": [0.0, 0.0, 0.0, 0.0]}

    # ── 실제 데이터 수집 (그룹 B · 렌치) ──

    def record_control(self, action: str, label: Optional[str] = None, sublabel: Optional[str] = None) -> Dict[str, Any]:
        with self.lock:
            if action == "clear":
                self._stop_rec_locked()
                if CSV_PATH.exists():
                    CSV_PATH.unlink()
                if RAW_PATH.exists():
                    RAW_PATH.unlink()
                self.rec_block_id = 0
                self.dataset_summary = self._scan_dataset()
                return {"ok": True, "dataset": self.dataset_summary}

            if action == "stop":
                self._stop_rec_locked()
                self.dataset_summary = self._scan_dataset()
                return {"ok": True, "recording": False, "dataset": self.dataset_summary}

            if action == "start":
                if not self._is_sender_alive() and not self.sim_enabled:
                    return {
                        "ok": False,
                        "error": "숙련자 Pico가 연결되어 있지 않습니다. Pico를 연결해 실제 신호를 받거나, 테스트 목적인 경우에만 가상 신호 모드를 켜세요.",
                    }
                if not label:
                    return {"ok": False, "error": "수집할 동작 라벨을 선택하세요."}
                DATA_DIR.mkdir(parents=True, exist_ok=True)
                if self._recorder is None:
                    self._recorder = PacketRecorder(RAW_PATH)
                if (label, sublabel) != (self.rec_label, self.rec_sublabel) or not self.rec_active:
                    self.rec_block_id += 1
                self.rec_active = True
                self.rec_label = label
                self.rec_sublabel = sublabel or label
                return {
                    "ok": True,
                    "recording": True,
                    "label": self.rec_label,
                    "sublabel": self.rec_sublabel,
                    "block_id": self.rec_block_id,
                }
            return {"ok": False, "error": f"알 수 없는 녹화 명령: {action}"}

    def _stop_rec_locked(self) -> None:
        self.rec_active = False
        self.rec_label = None
        self.rec_sublabel = None
        if self._recorder is not None:
            self._recorder.close()
            self._recorder = None

    def _append_csv_row(self, feats: Dict[str, float], label: str, sublabel: str, block_id: int) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        need_hdr = not CSV_PATH.exists()
        with CSV_PATH.open("a", encoding="utf-8", newline="") as fp:
            w = csv.writer(fp)
            if need_hdr:
                w.writerow(["timestamp", "block_id", "label", "sublabel"] + list(FEATURE_NAMES))
            w.writerow([f"{time.time():.3f}", block_id, label, sublabel] + [round(float(feats.get(k, 0.0)), 5) for k in FEATURE_NAMES])

    # ── 실제 개인 보정 (5초: 2초 힘 빼기 → 3초 꽉 쥐기) ──

    def start_calibration(self) -> Dict[str, Any]:
        with self.lock:
            if not self._is_sender_alive() and not self.sim_enabled:
                return {"ok": False, "error": "숙련자 Pico가 연결되어 있지 않아 개인 보정을 실행할 수 없습니다."}
            self.cal_state = {
                "phase": "rest",
                "t0": time.monotonic(),
                "rest_e1": [], "rest_e2": [], "rest_fmg": [], "rest_tip": [], "rest_gyro": [],
                "grip_e1": [], "grip_e2": [], "grip_fmg": [], "grip_tip": [],
                "done": False,
            }
            return {"ok": True}

    def _step_calibration(self, pkt: SensorPacket) -> None:
        cs = self.cal_state
        if cs is None or cs.get("done"):
            return
        elapsed = time.monotonic() - cs["t0"]
        if cs["phase"] == "rest":
            if elapsed > 0.35:
                cs["rest_e1"].extend(pkt.emg1)
                cs["rest_e2"].extend(pkt.emg2)
                for fr in pkt.slow_frames:
                    cs["rest_fmg"].append(fr["fmg"])
                    cs["rest_tip"].append(fr["tip"])
                    cs["rest_gyro"].append(fr["gyro_dps"])
            if elapsed >= 2.0:
                cs["phase"] = "grip"
                cs["t0"] = time.monotonic()
        elif cs["phase"] == "grip":
            if elapsed > 0.6:
                cs["grip_e1"].extend(pkt.emg1)
                cs["grip_e2"].extend(pkt.emg2)
                for fr in pkt.slow_frames:
                    cs["grip_fmg"].append(fr["fmg"])
                    cs["grip_tip"].append(fr["tip"])
            if elapsed >= 3.0:
                if cs["rest_fmg"] and cs["grip_fmg"]:
                    self.calib = compute_calibration(
                        rest_emg1=cs["rest_e1"], rest_emg2=cs["rest_e2"],
                        rest_fmg=cs["rest_fmg"], rest_tip=cs["rest_tip"], rest_gyro=cs["rest_gyro"],
                        grip_emg1=cs["grip_e1"], grip_emg2=cs["grip_e2"],
                        grip_fmg=cs["grip_fmg"], grip_tip=cs["grip_tip"],
                    )
                    save_calibration(self.calib, CALIB_PATH)
                    self.has_calib_file = True
                    self.recognizer = self._build_recognizer()
                cs["done"] = True
                cs["done_at"] = time.monotonic()

    # ── 실제 Hands_WRENCH Random Forest 학습 (백그라운드 스레드) ──

    def start_training(self, preset_name: str = "v3", source: str = "real", tag: str = "") -> Dict[str, Any]:
        with self.lock:
            if self.train_job["running"]:
                return {"ok": False, "error": "이미 학습이 진행 중입니다."}
            if preset_name not in hw_presets.PRESETS:
                return {"ok": False, "error": f"지원하지 않는 프리셋: {preset_name}"}
            if source == "real":
                ds = self._scan_dataset()
                if ds["total_samples"] < 40 or ds["by_label"].get("WRENCH", 0) < 15:
                    return {
                        "ok": False,
                        "error": f"실제 수집 데이터가 부족합니다 (현재 총 {ds['total_samples']}샘플, WRENCH {ds['by_label'].get('WRENCH', 0)}샘플). 먼저 Pico를 연결해 각 동작을 수집하거나 '합성 벤치마크 검증 학습'을 사용하세요.",
                    }
            self.train_job = {"running": True, "pct": 5, "stage": "학습 준비 중...", "error": None, "last_model": None}

        t = threading.Thread(target=self._train_worker, args=(preset_name, source, tag), daemon=True)
        t.start()
        return {"ok": True}

    def _train_worker(self, preset_name: str, source: str, tag: str) -> None:
        try:
            preset = hw_presets.get(preset_name)
            cfg = preset.config
            fnames = preset.features

            if source == "real":
                self._set_train_progress(15, "실제 수집 세션 로드 및 특징 추출 중...")
                X, y, blocks, subs = self._load_real_training_data(preset)
                source_ko = "실제 Pico 수집 데이터"
            else:
                self._set_train_progress(15, f"Hands_WRENCH 3D 물리 벤치마크 생성 중 ({preset_name})...")
                X, y, blocks, subs = self._build_benchmark_dataset(preset)
                source_ko = "Hands_WRENCH 3D 합성 벤치마크 (검증용)"

            self._set_train_progress(55, f"블록 단위 검증 분할 및 Random Forest 100트리 학습 중 ({len(y)}샘플)...")
            head_f, tail_f = preset.guard_frames()
            if head_f > 0 or tail_f > 0:
                mask = guard_mask(y, blocks, head_f, tail_f)
                if int(np.sum(mask)) >= 40 and "WRENCH" in set(np.asarray(y)[mask]):
                    X = X[mask]
                    y = [lbl for lbl, keep in zip(y, mask) if keep]
                    blocks = [b for b, keep in zip(blocks, mask) if keep]
                    subs = [s for s, keep in zip(subs, mask) if keep]

            clf = WrenchClassifier(cfg.model, feature_names=fnames, preset=preset.name)
            report = clf.fit_and_evaluate(X, y, blocks, sublabels=subs, infer_hz=cfg.sampling.infer_hz)

            self._set_train_progress(85, "모델 저장 및 평가 지표 기록 중...")
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_tag = "".join(c for c in tag if c.isalnum() or c in ("-", "_"))[:18]
            suffix = f"_{safe_tag}" if safe_tag else f"_{source}"
            filename = f"rf_wrench_{preset.name}{suffix}_{ts}.pkl"
            out_path = DATA_DIR / filename

            clf.meta = {
                "source": source,
                "source_ko": source_ko,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "n_total": int(len(y)),
                "scatter_points": _sample_scatter_points(X, y, fnames),
            }
            clf.save(out_path)
            self.refresh_models()

            with self.lock:
                self.train_job = {
                    "running": False,
                    "pct": 100,
                    "stage": f"학습 완료 · {filename}",
                    "error": None,
                    "last_model": {
                        "filename": filename,
                        "preset": preset.name,
                        "source": source,
                        "source_ko": source_ko,
                        "report": _report_to_clean_dict(report),
                    },
                }
        except Exception as exc:
            traceback.print_exc()
            with self.lock:
                self.train_job = {
                    "running": False,
                    "pct": 0,
                    "stage": "학습 실패",
                    "error": str(exc),
                    "last_model": None,
                }

    def _set_train_progress(self, pct: int, stage: str) -> None:
        with self.lock:
            self.train_job["pct"] = pct
            self.train_job["stage"] = stage

    def _load_real_training_data(self, preset: hw_presets.Preset) -> Tuple[np.ndarray, List[str], List[int], List[str]]:
        """raw_session.jsonl이 있으면 선택 프리셋(v2/v3) 특징을 원시 패킷에서 직접 재추출하고, 없으면 dataset.csv를 읽는다."""
        if RAW_PATH.exists():
            X: List[List[float]] = []
            y: List[str] = []
            blocks: List[int] = []
            subs: List[str] = []
            ext = DualWindowExtractor(calib=self.calib, cfg=preset.config)
            prev_block = -1
            for pkt, lbl, sub, bid in PacketReplayer(RAW_PATH):
                if not lbl:
                    continue
                if bid != prev_block:
                    ext.reset()
                    prev_block = bid
                ext.push_packet(pkt.emg1, pkt.emg2, pkt.slow_frames)
                if ext.ready and ext.packet_count % preset.config.sampling.packets_per_infer == 0:
                    X.append(ext.extract_vector(preset.features))
                    y.append(str(lbl))
                    blocks.append(int(bid))
                    subs.append(str(sub or lbl))
            if len(y) >= 30 and "WRENCH" in set(y):
                return np.asarray(X, dtype=np.float32), y, blocks, subs

        if preset.name != "v2":
            raise ValueError("dataset.csv에는 v2(25특징)만 저장되어 있습니다. v3 학습은 원시 패킷(raw_session.jsonl)이 필요합니다.")
        X2, y2, blocks2, subs2 = [], [], [], []
        with CSV_PATH.open("r", encoding="utf-8", newline="") as fp:
            for row in csv.DictReader(fp):
                X2.append([float(row[k]) for k in FEATURE_NAMES])
                y2.append(row["label"])
                blocks2.append(int(row["block_id"]))
                subs2.append(row.get("sublabel") or row["label"])
        return np.asarray(X2, dtype=np.float32), y2, blocks2, subs2

    def _build_benchmark_dataset(self, preset: hw_presets.Preset) -> Tuple[np.ndarray, List[str], List[int], List[str]]:
        """Hands_WRENCH SyntheticBench 7시나리오 × 3독립블록으로 실제 RF 검증 데이터셋 생성."""
        cfg = preset.config
        bench = SyntheticBench(seed=int(time.time()) % 10000)
        rest_pkts = bench.generate_scenario("CALIB_REST", 2.0)
        grip_pkts = bench.generate_scenario("CALIB_GRIP", 3.0)
        calib = compute_calibration(
            rest_emg1=[v for p in rest_pkts for v in p.emg1],
            rest_emg2=[v for p in rest_pkts for v in p.emg2],
            rest_fmg=[fr["fmg"] for p in rest_pkts for fr in p.slow_frames],
            rest_tip=[fr["tip"] for p in rest_pkts for fr in p.slow_frames],
            rest_gyro=[fr["gyro_dps"] for p in rest_pkts for fr in p.slow_frames],
            grip_emg1=[v for p in grip_pkts for v in p.emg1],
            grip_emg2=[v for p in grip_pkts for v in p.emg2],
            grip_fmg=[fr["fmg"] for p in grip_pkts for fr in p.slow_frames],
            grip_tip=[fr["tip"] for p in grip_pkts for fr in p.slow_frames],
        )
        plan = [
            ("IDLE", "IDLE", "idle_rest", (0.0, 0.0, 1.0)),
            ("WRENCH_RATCHET", "WRENCH", "wrench_power_ratchet", (0.7, 0.7, 0.1)),
            ("WRENCH_THUMB_PUSH", "WRENCH", "wrench_thumb_push", (0.2, 0.8, 0.5)),
            ("WRENCH_SLOW_SPANNER", "WRENCH", "wrench_slow_spanner", (0.6, 0.2, 0.7)),
            ("GRIP_STILL", "GRIP_STILL", "grip_static", (0.0, 0.0, 1.0)),
            ("WAVE_EMPTY", "WAVE_EMPTY", "wave_empty", (0.0, 0.0, 1.0)),
            ("OTHER_TOOL_HAMMER", "OTHER_TOOL", "other_tool_hammer", (0.0, 0.0, 1.0)),
        ]
        X: List[List[float]] = []
        y: List[str] = []
        blocks: List[int] = []
        subs: List[str] = []
        block_id = 0
        for rep in range(3):
            self._set_train_progress(20 + rep * 10, f"벤치마크 블록 {rep + 1}/3 특징 추출 중...")
            for scen, lbl, sub, axis in plan:
                block_id += 1
                ext = DualWindowExtractor(calib=calib, cfg=cfg)
                tilt = (axis[0] + 0.14 * rep, axis[1] - 0.11 * rep, axis[2] + 0.06 * rep)
                for pkt in bench.generate_scenario(scen, duration_s=7.5, bolt_axis=tilt):
                    ext.push_packet(pkt.emg1, pkt.emg2, pkt.slow_frames)
                    if ext.ready and ext.packet_count % cfg.sampling.packets_per_infer == 0:
                        X.append(ext.extract_vector(preset.features))
                        y.append(lbl)
                        blocks.append(block_id)
                        subs.append(sub)
        return np.asarray(X, dtype=np.float32), y, blocks, subs

    # ── 네트워크 실제 진단 ──

    def probe_network(self, kind: str) -> Dict[str, Any]:
        with self.lock:
            self.local_ip = detect_local_ip()
            sender_ok = self._is_sender_alive()
            recv_ok = self._is_receiver_alive()

            if kind in ("discover", "all"):
                if self.bridge is None:
                    self._add_net_log("err", f"UDP 6002 탐색 불가: {self.udp_error}")
                else:
                    self._add_net_log("ok", f"UDP 6002 SH? 탐색 응답기 가동 중 (PC {self.local_ip})")
                    if sender_ok:
                        self._add_net_log("ok", f"숙련자 Pico 응답 확인: {self.sender_ip}")
                    else:
                        self._add_net_log("err", "숙련자 Pico 미발견 · Pico 전원 및 같은 2.4 GHz Wi-Fi SSID 확인")

            if kind in ("w1", "all"):
                if sender_ok:
                    self._add_net_log("ok", f"UDP 6100 'W1' 수신 정상 ({self.sender_ip} · {self._packet_rate():.1f} pkt/s)")
                else:
                    self._add_net_log("err", f"UDP 6100 수신 패킷 없음 (최근 1초 0 pkt/s · 방화벽 UDP 6100 허용 확인)")

            if kind in ("ping", "test", "all"):
                self.test_icon_until = time.monotonic() + 2.0
                if self.bridge is not None and recv_ok:
                    sent = self.bridge.send_result(state=1, prob_pct=99, ring=1, flags=1)
                    if sent:
                        self._add_net_log("ok", f"UDP 6101 → {self.receiver_ip} 'WR' TEST 패킷 송신 완료")
                    else:
                        self._add_net_log("err", f"UDP 6101 송신 실패 ({self.receiver_ip})")
                else:
                    self._add_net_log("err", "보조자 Pico HELLO 미수신 → 'WR' 테스트 패킷을 보낼 대상 IP가 없습니다")

            return {"ok": True, "net": self._network_snapshot()}

    # ── 실시간 수신 & 추론 루프 (50 Hz) ──

    def _is_sender_alive(self) -> bool:
        return (time.monotonic() - self.last_pkt_ts) < 1.2

    def _is_receiver_alive(self) -> bool:
        return (time.monotonic() - self.last_recv_ts) < 5.0

    def _packet_rate(self) -> float:
        now = time.monotonic()
        recent = [t for t in self.pkt_times if now - t <= 2.0]
        if len(recent) < 2:
            return 0.0
        span = max(0.2, recent[-1] - recent[0])
        return min(60.0, (len(recent) - 1) / span)

    def _run_loop(self) -> None:
        last_push = 0.0
        last_sim_t = time.monotonic()
        while self.running:
            pkt: Optional[SensorPacket] = None
            from_real_udp = False

            if self.bridge is not None:
                pkt = self.bridge.poll_packet(timeout_s=0.004 if self.sim_enabled else 0.015)
                if self.bridge.receiver_addr is not None:
                    now = time.monotonic()
                    if self.receiver_ip != self.bridge.receiver_addr[0]:
                        self.receiver_ip = self.bridge.receiver_addr[0]
                        self._add_net_log("ok", f"보조자 Pico 연결됨: {self.receiver_ip} (UDP 6101 HELLO)")
                    self.last_recv_ts = now
                    med_rtt = self.bridge.pop_median_rtt_ms()
                    if med_rtt is not None:
                        self.rtts_ms.append(med_rtt)
                if pkt is not None:
                    from_real_udp = True
                    if self.bridge.sender_addr and self.sender_ip != self.bridge.sender_addr[0]:
                        self.sender_ip = self.bridge.sender_addr[0]
                        self._add_net_log("ok", f"숙련자 Pico 스트림 연결됨: {self.sender_ip} (UDP 6100 'W1')")
            else:
                time.sleep(0.005 if self.sim_enabled else 0.015)

            if pkt is not None:
                with self.lock:
                    self._process_packet(pkt, from_real_udp)
            elif self.sim_enabled:
                now = time.monotonic()
                if now - last_sim_t > 0.12:
                    last_sim_t = now - 0.02
                n_gen = 0
                while now - last_sim_t >= 0.02 and n_gen < 3:
                    last_sim_t += 0.02
                    n_gen += 1
                    if not self._sim_queue:
                        self._sim_queue.extend(self._sim_bench.generate_scenario(self.sim_action, 1.0))
                    sim_pkt = self._sim_queue.popleft()
                    with self.lock:
                        self._process_packet(sim_pkt, False)

            # 20 Hz 로 SSE 클라이언트에 실시간 상태 푸시
            now = time.monotonic()
            if now - last_push >= 0.05:
                last_push = now
                self._broadcast_sse()

    def _process_packet(self, pkt: SensorPacket, from_real_udp: bool) -> None:
        now = time.monotonic()
        if from_real_udp:
            self.last_pkt_ts = now
            self.pkt_times.append(now)
            self.pkt_total += 1
            if self._last_seq is not None:
                gap = (pkt.seq - self._last_seq) & 0xFFFF
                if 1 < gap < 200:
                    self.pkt_lost += gap - 1
            self._last_seq = pkt.seq

        # 녹화 중이면 원시 패킷 저장
        if self.rec_active and self._recorder is not None:
            self._recorder.write(pkt, label=self.rec_label, sublabel=self.rec_sublabel, block_id=self.rec_block_id)

        # 개인 보정 진행 중이면 샘플 누적
        if self.cal_state is not None:
            self._step_calibration(pkt)

        # EMG 10ms RMS 포락선 + 채널 활성 체크
        c = self.calib
        for ch, samples in ((0, pkt.emg1), (1, pkt.emg2)):
            dc = c.emg_dc[ch]
            for half in (samples[:10], samples[10:20]):
                rms = math.sqrt(sum((v - dc) ** 2 for v in half) / max(1, len(half)))
                self.emg_env[ch].append(rms)
            spread = max(samples) - min(samples) if samples else 0
            self._ch_recent[f"emg{ch + 1}"].append(1 if spread > 1 else 0)
            self.latest_raw["emg"][ch] = float(self.emg_env[ch][-1])
            self.latest_norm["emg"][ch] = normalize_value(self.latest_raw["emg"][ch], c.emg_rest[ch], c.emg_grip[ch], 20.0, 1.5)

        # 100 Hz 느린 프레임 (FMG 4, FSR 4, IMU 6축)
        dt = 0.01
        tip_keys = ("T", "I", "M", "P")
        for fr in pkt.slow_frames:
            fmg = fr["fmg"]
            tip = fr["tip"]
            gx, gy, gz = fr["gyro_dps"]
            ax, ay, az = fr["acc_g"]
            for k in range(4):
                self.fmg_hist[k].append(float(fmg[k]))
                self.tip_hist[k].append(float(tip[k]))
                self._ch_recent[f"fmg{k + 1}"].append(1 if fmg[k] > 1 else 0)
                self._ch_recent[tip_keys[k]].append(1 if tip[k] > 1 else 0)
                self.latest_raw["fmg"][k] = float(fmg[k])
                self.latest_raw["tip"][k] = float(tip[k])
                self.latest_norm["fmg"][k] = normalize_value(float(fmg[k]), c.fmg_rest[k], c.fmg_grip[k], 35.0, 1.5)
                self.latest_norm["tip"][k] = normalize_value(float(tip[k]), c.tip_rest[k], c.tip_grip[k], 35.0, 1.5)

            imu_alive = (abs(ax) + abs(ay) + abs(az) + abs(gx) + abs(gy) + abs(gz)) > 0.02
            self._ch_recent["imu"].append(1 if imu_alive else 0)

            bx, by, bz = c.gyro_bias
            gx2, gy2, gz2 = gx - bx, gy - by, gz - bz
            self.gyro_hist.append((gx2, gy2, gz2))

            # IMU 상보 필터 (가속도 중력 보정 + 자이로 적분)
            acc_roll = math.degrees(math.atan2(-ax, max(1e-4, math.hypot(ay, az))))
            acc_pitch = math.degrees(math.atan2(ay, max(1e-4, math.hypot(ax, az))))
            self.orient["roll"] = 0.96 * (self.orient["roll"] + gy2 * dt) + 0.04 * acc_roll
            self.orient["pitch"] = 0.96 * (self.orient["pitch"] + gx2 * dt) + 0.04 * acc_pitch
            self.orient["yaw"] = (self.orient["yaw"] + gz2 * dt) * 0.996

            w_par = gx2 * self.u1[0] + gy2 * self.u1[1] + gz2 * self.u1[2]
            self.omega_hist.append(w_par)

        # Hands_WRENCH 실제 추론 엔진 실행 (10 Hz)
        frame: Optional[InferenceFrame] = self.recognizer.step_packet(
            pkt.emg1, pkt.emg2, pkt.slow_frames, seq=pkt.seq if from_real_udp else None
        )
        if frame is not None:
            self.u1, self.r_uni = _pca_axis(list(self.gyro_hist))
            f = frame.features
            if self.rec_active and self.rec_label:
                self._append_csv_row(f, self.rec_label, self.rec_sublabel or self.rec_label, self.rec_block_id)

            # 보조자 Pico로 실제 UDP 6101 'WR' 패킷 송신 (실연결일 때)
            if self.bridge is not None and self._is_receiver_alive() and time.monotonic() > self.test_icon_until:
                self.bridge.send_result(state=frame.state, prob_pct=frame.prob_pct)

            probs = dict(frame.probs) if frame.probs else {
                "IDLE": 1.0 - frame.raw_prob, "WRENCH": frame.raw_prob, "GRIP_STILL": 0.0, "WAVE_EMPTY": 0.0
            }
            p_w = float(frame.hysteresis.smooth_prob)
            th_on = self.recognizer.cfg.hysteresis.enter_prob
            self.votes.append({"p": round(p_w, 2), "pass": p_w >= th_on})

            rot_x = min(1.04, max(0.0, f.get("e_rot", 0.0) * (0.35 + 0.65 * f.get("r_uni", 0.0))))
            grip_y = min(1.10, max(0.0, max(
                0.45 * 0.5 * (f.get("emg1_rms", 0.0) + f.get("emg2_rms", 0.0))
                + 0.35 * f.get("fmg_mean", 0.0) + 0.20 * f.get("fsr_max", 0.0),
                0.48 * f.get("fsr_max", 0.0) + 0.36 * f.get("fmg_mean", 0.0),
            )))
            self.trail.append([round(rot_x, 3), round(grip_y, 3)])

            pred_cls = "WRENCH" if frame.state == 1 else (
                frame.top_class if frame.top_class in ("IDLE", "GRIP_STILL", "WAVE_EMPTY", "OTHER_TOOL") else "IDLE"
            )
            self.timeline.append({"pred": pred_cls, "out": frame.state, "p": round(p_w, 2)})

            self.last_frame = {
                "state": frame.state,
                "top_class": frame.top_class,
                "display_cls": pred_cls,
                "raw_prob": round(float(frame.raw_prob), 3),
                "smooth_prob": round(p_w, 3),
                "probs": {k: round(float(v), 3) for k, v in probs.items()},
                "gate_passed": bool(frame.gate.passed),
                "gate_reason": frame.gate.reason,
                "on_cnt": int(frame.hysteresis.enter_streak),
                "off_cnt": int(frame.hysteresis.exit_streak),
                "infer_ms": round(float(frame.infer_ms), 2),
                "features": {k: round(float(v), 3) for k, v in f.items()},
                "has_model": self.active_classifier is not None,
            }

    # ── 상태 스냅샷 (REST & SSE) ──

    def _channel_conn_map(self) -> Dict[str, bool]:
        alive = self._is_sender_alive() or self.sim_enabled
        if not alive:
            return {k: False for k in self._ch_recent}
        out: Dict[str, bool] = {}
        for k, q in self._ch_recent.items():
            # 데이터가 막 들어오기 시작했으면 True, 20프레임 연속 0이면 단선/미연결로 판단
            out[k] = True if len(q) < 10 else (sum(q) > 0)
        return out

    def _network_snapshot(self) -> Dict[str, Any]:
        sender_ok = self._is_sender_alive()
        recv_ok = self._is_receiver_alive()
        rtts = list(self.rtts_ms)
        return {
            "pc_ip": self.local_ip,
            "udp_bound": self.bridge is not None,
            "udp_error": self.udp_error,
            "sender_connected": sender_ok,
            "sender_ip": self.sender_ip,
            "sender_rate": round(self._packet_rate(), 1) if sender_ok else 0.0,
            "sender_loss_pct": round(100.0 * self.pkt_lost / max(1, self.pkt_total + self.pkt_lost), 1) if sender_ok else 0.0,
            "receiver_connected": recv_ok,
            "receiver_ip": self.receiver_ip,
            "rtt_med": round(float(statistics.median(rtts)), 1) if rtts else None,
            "rtt_max": round(float(max(rtts)), 1) if rtts else None,
            "log": list(self.net_log),
        }

    def full_state(self) -> Dict[str, Any]:
        with self.lock:
            cal_view = None
            if self.cal_state is not None:
                cs = self.cal_state
                if cs.get("done"):
                    if time.monotonic() - cs.get("done_at", 0) > 2.5:
                        self.cal_state = None
                    else:
                        cal_view = {"phase": "done", "progress": 1.0, "msg": "개인 보정 완료 (calib.json 저장됨)"}
                else:
                    el = time.monotonic() - cs["t0"]
                    if cs["phase"] == "rest":
                        cal_view = {"phase": "rest", "progress": min(0.4, (el / 2.0) * 0.4), "msg": f"1/2 힘 빼기 · {max(0.0, 2.0 - el):.1f}s"}
                    else:
                        cal_view = {"phase": "grip", "progress": min(1.0, 0.4 + (el / 3.0) * 0.6), "msg": f"2/2 꽉 쥐기 · {max(0.0, 3.0 - el):.1f}s"}

            return {
                "ts": round(time.time(), 3),
                "source": "sim" if (self.sim_enabled and not self._is_sender_alive()) else ("live" if self._is_sender_alive() else "idle"),
                "sim_enabled": self.sim_enabled,
                "sim_action": self.sim_action,
                "has_calib": self.has_calib_file,
                "preset": self.preset_name,
                "opts": dict(self.opts),
                "conn": self._channel_conn_map(),
                "raw": {k: [round(v, 1) for v in arr] for k, arr in self.latest_raw.items()},
                "norm": {k: [round(v, 3) for v in arr] for k, arr in self.latest_norm.items()},
                "orient": {k: round(v, 1) for k, v in self.orient.items()},
                "u1": self.u1,
                "r_uni": round(self.r_uni, 3),
                "omega_now": round(float(self.omega_hist[-1]), 1) if self.omega_hist else 0.0,
                "strips": {
                    "emg1": [round(v, 1) for v in list(self.emg_env[0])[-250::2]],
                    "emg2": [round(v, 1) for v in list(self.emg_env[1])[-250::2]],
                    "fmg": [[round(v, 1) for v in list(q)[-250::2]] for q in self.fmg_hist],
                    "tip": [[round(v, 1) for v in list(q)[-250::2]] for q in self.tip_hist],
                    "omega": [round(v, 1) for v in list(self.omega_hist)[-250::2]],
                },
                "infer": self.last_frame,
                "votes": list(self.votes),
                "trail": list(self.trail),
                "timeline": list(self.timeline)[-150:],
                "test_icon": time.monotonic() < self.test_icon_until,
                "net": self._network_snapshot(),
                "active_model": self.active_model_file,
                "scatter_points": self.active_scatter,
                "models": self.models_cache,
                "groups": ACTION_GROUPS,
                "record_labels": WRENCH_RECORD_LABELS,
                "recording": {
                    "active": self.rec_active,
                    "label": self.rec_label,
                    "sublabel": self.rec_sublabel,
                    "block_id": self.rec_block_id,
                },
                "dataset": self._scan_dataset() if self.rec_active else self.dataset_summary,
                "train": dict(self.train_job),
                "cal": cal_view,
            }

    def subscribe_sse(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=4)
        with self.lock:
            self._sse_clients.append(q)
        return q

    def unsubscribe_sse(self, q: queue.Queue) -> None:
        with self.lock:
            if q in self._sse_clients:
                self._sse_clients.remove(q)

    def _broadcast_sse(self) -> None:
        with self.lock:
            if not self._sse_clients:
                return
            clients = list(self._sse_clients)
        payload = f"data: {json.dumps(self.full_state(), ensure_ascii=False)}\n\n".encode("utf-8")
        for q in clients:
            try:
                q.put_nowait(payload)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(payload)
                except queue.Empty:
                    pass

    def close(self) -> None:
        self.running = False
        with self.lock:
            self._stop_rec_locked()
        if self.bridge is not None:
            self.bridge.close()


# ───────────────────────── HTTP + SSE 핸들러 ─────────────────────────

def make_handler(hub: DashboardHub):
    class HubHandler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(WEB_DIR), **kwargs)

        def log_message(self, format: str, *args) -> None:
            pass  # 콘솔 스팸 방지

        def _send_json(self, obj: Any, status: int = 200) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> Dict[str, Any]:
            n = int(self.headers.get("Content-Length", "0") or "0")
            if n <= 0:
                return {}
            return json.loads(self.rfile.read(n).decode("utf-8"))

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/api/state":
                self._send_json(hub.full_state())
                return
            if parsed.path == "/api/stream":
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                q = hub.subscribe_sse()
                try:
                    # 접속 즉시 1프레임 전송
                    init_msg = f"data: {json.dumps(hub.full_state(), ensure_ascii=False)}\n\n".encode("utf-8")
                    self.wfile.write(init_msg)
                    self.wfile.flush()
                    while hub.running:
                        try:
                            chunk = q.get(timeout=2.0)
                            self.wfile.write(chunk)
                            self.wfile.flush()
                        except queue.Empty:
                            self.wfile.write(b": keepalive\n\n")
                            self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    hub.unsubscribe_sse(q)
                return
            if parsed.path == "/":
                self.path = "/index.html"
            super().do_GET()

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            try:
                body = self._read_json()
            except Exception as exc:
                self._send_json({"ok": False, "error": f"JSON 파싱 오류: {exc}"}, 400)
                return

            if parsed.path == "/api/options":
                self._send_json(hub.set_options(body))
            elif parsed.path == "/api/sim":
                self._send_json(hub.set_sim_mode(body.get("enabled", False), body.get("action")))
            elif parsed.path == "/api/cal/start":
                self._send_json(hub.start_calibration())
            elif parsed.path == "/api/net/probe":
                self._send_json(hub.probe_network(str(body.get("kind", "all"))))
            elif parsed.path == "/api/lab/record":
                self._send_json(hub.record_control(str(body.get("action", "stop")), body.get("label"), body.get("sublabel")))
            elif parsed.path == "/api/lab/train":
                self._send_json(hub.start_training(
                    preset_name=str(body.get("preset", "v3")),
                    source=str(body.get("source", "real")),
                    tag=str(body.get("tag", "")),
                ))
            elif parsed.path == "/api/lab/activate":
                self._send_json(hub.activate_model(body.get("filename")))
            elif parsed.path == "/api/lab/delete":
                self._send_json(hub.delete_model(str(body.get("filename", ""))))
            else:
                self._send_json({"ok": False, "error": "알 수 없는 API 경로"}, 404)

    return HubHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="Synchronizing Hands · 실시간 UDP 허브 & 모델 학습소 서버")
    parser.add_argument("--host", default="127.0.0.1", help="웹 서버 바인드 주소 (기본 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="웹 대시보드 포트 (기본 8765)")
    parser.add_argument("--no-udp", action="store_true", help="UDP 6002/6100/6101 바인딩 생략 (테스트용)")
    args = parser.parse_args()

    hub = DashboardHub(udp_enabled=not args.no_udp)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(hub))
    print("=" * 72)
    print(f"  Synchronizing Hands 대시보드 허브 실행 중")
    print(f"  브라우저 접속 : http://{args.host}:{args.port}")
    print(f"  PC 실제 IP    : {hub.local_ip}")
    print(f"  UDP 포트      : 6002(탐색) · 6100(숙련자 W1) · 6101(보조자 WR/HELLO)")
    print(f"  모델 폴더     : {DATA_DIR} (현재 {len(hub.models_cache)}개 저장됨)")
    print("  종료: Ctrl+C")
    print("=" * 72)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        hub.close()


if __name__ == "__main__":
    main()
