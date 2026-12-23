"""채점: 판단 시스템을 세션에 흘려 보내고 "사람이 느끼는" 숫자로 채점한다.

프레임 정확도(0.1초마다 맞았나)는 사람이 체감하는 것과 다르다. 그래서 사건 단위로 센다.
  - 렌치 한 판(bout)  : 렌치를 실제로 돌린 연속 구간 (재파지 틈 포함)
  - 잡음   : 그 판 안에서 아이콘이 처음 켜졌나 / 켜지기까지 걸린 시간(확정 지연)
  - 유지   : 판 동안 아이콘이 켜져 있던 비율, 중간에 꺼졌다 켜진 횟수(깜빡임)
  - 해제   : 판이 끝나고 아이콘이 꺼지기까지 걸린 시간
  - 오탐   : 렌치가 아닌데 아이콘이 켜진 횟수 (10분당) + 무슨 동작 때문이었나

비교할 시스템
  - figma_v1 : 예전 Feature_1/Wrench (sim/figma_v1_features.py 사본, 피그마 01·05 그대로: 0.2 s + 1.0 s, 21특징, 4클래스, P≥0.6 5중3 다수결)
  - v2       : main 지금 엔진 (0.25 s + 1.5 s, 25특징, 5클래스, 물리 게이트, EMA+슈미트)
  - v3       : v2 + 물리 결함 수정 (engine/presets.py)
"""

from __future__ import annotations

import math
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..link.packets import SensorPacket
from .actions import ACTIONS
from .scenarios import Session

SEND_TO_SCREEN_S = 0.17   # 판단 → 보조자 화면에 그려질 때까지 (Wi-Fi 약 10 ms + GC9A01 그리기 약 150 ms, 추정)


@dataclass
class Decision:
    t_ms: int        # 판단이 나온 시각 (그 패킷이 PC에 도착한 시각)
    sent_ms: int     # 그 패킷을 Pico가 보낸 시각
    state: int       # 1 = 렌치 아이콘
    prob: float


@dataclass
class Dataset:
    X: List[List[float]] = field(default_factory=list)
    y: List[str] = field(default_factory=list)
    blocks: List[int] = field(default_factory=list)
    subs: List[str] = field(default_factory=list)

    def extend(self, other: "Dataset") -> None:
        self.X += other.X
        self.y += other.y
        self.blocks += other.blocks
        self.subs += other.subs


# ───────────────────────── 시스템: 피그마 v1 ─────────────────────────

def _load_v1():
    import importlib.util
    from pathlib import Path
    v1_path = Path(__file__).resolve().parents[2] / "_legacy" / "figma_v1_features.py"
    spec = importlib.util.spec_from_file_location("figma_v1_features", v1_path)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(f"레거시 비교 기준 파일이 없습니다: {v1_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FigmaV1System:
    """예전 Feature_1/Wrench 특징 코드(figma_v1_features.py)를 그대로 돌린다 (step1 보정식, step5 다수결)."""

    name = "figma_v1"
    classes = ("IDLE", "WRENCH", "GRIP_STILL", "WAVE_EMPTY")

    def __init__(self, prob_th: float = 0.60, vote_n: int = 5, vote_k: int = 3) -> None:
        self.mod = _load_v1()
        self.calib: Dict = dict(self.mod.DEFAULT_CALIB)
        self.model = None
        self.wrench_idx = 0
        self.prob_th, self.vote_n, self.vote_k = prob_th, vote_n, vote_k

    def calibrate(self, rest: Sequence[SensorPacket], grip: Sequence[SensorPacket]) -> None:
        r1 = [v for p in rest for v in p.emg1]
        r2 = [v for p in rest for v in p.emg2]
        g1 = [v for p in grip for v in p.emg1]
        g2 = [v for p in grip for v in p.emg2]
        dc1, dc2 = sum(r1) / len(r1), sum(r2) / len(r2)
        rms = lambda xs, dc: math.sqrt(sum((v - dc) ** 2 for v in xs) / len(xs))
        rf = [fr for p in rest for fr in p.slow_frames]
        gf = [fr for p in grip for fr in p.slow_frames]
        p90 = lambda xs: sorted(xs)[int(len(xs) * 0.9)]
        e_rest = [rms(r1, dc1), rms(r2, dc2)]
        fmg_rest = [sum(f["fmg"][c] for f in rf) / len(rf) for c in range(4)]
        tip_rest = [sum(f["tip"][c] for f in rf) / len(rf) for c in range(4)]
        self.calib = {
            "emg_dc": [dc1, dc2],
            "emg_rest": e_rest,
            "emg_grip": [max(e_rest[0] + 40.0, rms(g1, dc1)), max(e_rest[1] + 40.0, rms(g2, dc2))],
            "fmg_rest": fmg_rest,
            "fmg_grip": [max(fmg_rest[c] + 50.0, p90([f["fmg"][c] for f in gf])) for c in range(4)],
            "tip_rest": tip_rest,
            "tip_grip": [max(tip_rest[c] + 50.0, p90([f["tip"][c] for f in gf])) for c in range(4)],
            "gyro_bias": [sum(f["gyro_dps"][a] for f in rf) / len(rf) for a in range(3)],
        }

    def _stream(self, session: Session, want_labels: bool):
        buf = self.mod.DualWindowBuffer(self.calib)
        n = 0
        idx_of = {id(p): i for i, p in enumerate(session.packets)}
        for t, pkt in session.received():
            buf.push(pkt.emg1, pkt.emg2, pkt.slow_frames)
            n += 1
            if n % 5 or not buf.ready:
                continue
            yield t, pkt, idx_of[id(pkt)], buf.extract()

    def dataset(self, session: Session) -> Dataset:
        ds = Dataset()
        for _, _, i, f in self._stream(session, True):
            lab = session.keys[i]
            if lab and lab in self.classes:
                ds.X.append([f[k] for k in self.mod.FEATURE_NAMES])
                ds.y.append(lab)
                ds.blocks.append(session.blocks[i])
                ds.subs.append(session.key_subs[i])
        return ds

    def train(self, ds: Dataset) -> None:
        from sklearn.ensemble import RandomForestClassifier
        rf = RandomForestClassifier(n_estimators=100, max_depth=10, min_samples_leaf=3, class_weight="balanced",
                                    random_state=42, n_jobs=1)
        rf.fit(np.asarray(ds.X, dtype=np.float32), np.asarray(ds.y))
        self.model = rf
        self.wrench_idx = list(rf.classes_).index("WRENCH")

    def run(self, session: Session) -> List[Decision]:
        votes: deque = deque(maxlen=self.vote_n)
        out: List[Decision] = []
        for t, pkt, i, f in self._stream(session, False):
            p = float(self.model.predict_proba(np.asarray([[f[k] for k in self.mod.FEATURE_NAMES]], dtype=np.float32))[0][self.wrench_idx])
            votes.append(p >= self.prob_th)
            out.append(Decision(t, pkt.t_ms, 1 if sum(votes) >= self.vote_k else 0, p))
        return out


# ───────────────────────── 시스템: main 엔진 ─────────────────────────

class EngineSystem:
    """main 엔진 (프리셋으로 v2 / v3 선택)."""

    def __init__(self, preset: str = "v2") -> None:
        from ..engine import presets
        self.name = preset
        self.preset = presets.get(preset)
        self.cfg = self.preset.config
        self.calib = None
        self.clf = None

    def calibrate(self, rest: Sequence[SensorPacket], grip: Sequence[SensorPacket]) -> None:
        from ..engine.calibration import calibration_from_packets
        self.calib = calibration_from_packets(rest, grip, self.cfg)

    def _recognizer(self, classifier=None):
        from ..engine.recognizer import WrenchRecognizer
        return WrenchRecognizer(calib=self.calib, classifier=classifier, cfg=self.cfg)

    def dataset(self, session: Session) -> Dataset:
        """실제 녹화와 같은 함수(engine/dataset.py)로 학습 데이터를 만든다."""
        from ..engine.dataset import build_dataset
        idx_of = {id(p): i for i, p in enumerate(session.packets)}
        recs = []
        for _, pkt in session.received():
            i = idx_of[id(pkt)]
            recs.append((pkt, session.keys[i], session.key_subs[i], session.blocks[i]))
        d = build_dataset(recs, self.calib, self.preset)
        return Dataset(d.X, d.y, d.blocks, d.subs)

    def train(self, ds: Dataset) -> None:
        from ..engine.model import WrenchClassifier
        clf = WrenchClassifier(self.cfg.model, feature_names=self.preset.features, preset=self.preset.name)
        clf.fit_and_evaluate(np.asarray(ds.X, dtype=np.float32), ds.y, ds.blocks, sublabels=ds.subs,
                             infer_hz=self.cfg.sampling.infer_hz, quick=True)
        self.clf = clf

    def run(self, session: Session) -> List[Decision]:
        rec = self._recognizer(self.clf)
        out: List[Decision] = []
        for t, pkt in session.received():
            fr = rec.step_packet(pkt.emg1, pkt.emg2, pkt.slow_frames, seq=pkt.seq)
            if fr is not None:
                out.append(Decision(t, pkt.t_ms, fr.state, fr.raw_prob))
        return out


def make_system(name: str):
    return FigmaV1System() if name == "figma_v1" else EngineSystem(name)


# ───────────────────────── 채점 ─────────────────────────

def _runs(flags: Sequence[bool], times: Sequence[int], merge_ms: int = 300) -> List[Tuple[int, int]]:
    out: List[Tuple[int, int]] = []
    start = None
    for f, t in zip(flags, times):
        if f and start is None:
            start = t
        elif not f and start is not None:
            out.append((start, t))
            start = None
    if start is not None:
        out.append((start, times[-1]))
    merged: List[Tuple[int, int]] = []
    for s, e in out:
        if merged and s - merged[-1][1] < merge_ms:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    return merged


def score(session: Session, decisions: Sequence[Decision], release_allow_s: float = 2.0) -> Dict:
    """한 세션 채점. 시간은 모두 Pico 기준(보낸 시각) ms 로 맞춘다 (도착 지연은 따로 더한다)."""
    times = [t.t_ms for t in session.truths]
    bouts = _runs([t.wrench for t in session.truths], times)
    action_at = lambda ms: session.truths[min(len(times) - 1, max(0, (ms - times[0]) // 20))].action
    d_t = [d.t_ms for d in decisions]
    on = _runs([d.state == 1 for d in decisions], d_t, merge_ms=0)
    lag = float(np.median([d.t_ms - d.sent_ms for d in decisions])) if decisions else 0.0

    per_bout = []
    for s, e in bouts:
        ov = [(max(a, s), min(b, e)) for a, b in on if b > s and a < e]
        first = min((a for a, b in ov), default=None)
        covered = sum(b - a for a, b in ov)
        drops = sum(1 for a, b in on if s < b < e - 200 and first is not None and b > first)
        rel = None
        for a, b in on:
            if a <= e < b:
                rel = (b - e) / 1000.0
        per_bout.append({
            "start_s": s / 1000.0, "dur_s": (e - s) / 1000.0, "action": action_at(s + 1),
            "detected": first is not None,
            "latency_s": (first - s) / 1000.0 if first is not None else None,
            "coverage": covered / max(e - s, 1),
            "dropouts": drops,
            "release_s": rel,
        })

    fa = []
    for a, b in on:
        if not any(a < e + release_allow_s * 1000 and b > s - 200 for s, e in bouts):
            fa.append({"start_s": a / 1000.0, "dur_s": (b - a) / 1000.0, "action": action_at(a)})
    wrench_ms = sum(e - s for s, e in bouts)
    other_min = max((len(times) * 20 - wrench_ms) / 60000.0, 1e-6)
    det = [b for b in per_bout if b["detected"]]
    return {
        "session": session.name,
        "minutes": len(times) * 20 / 60000.0,
        "bouts": len(bouts),
        "detected": len(det),
        "latency_s": [b["latency_s"] for b in det],
        "coverage": [b["coverage"] for b in per_bout],
        "dropouts": sum(b["dropouts"] for b in per_bout),
        "release_s": [b["release_s"] for b in per_bout if b["release_s"] is not None],
        "fa": fa,
        "fa_per_10min": len(fa) / other_min * 10.0,
        "other_min": other_min,
        "net_lag_ms": lag,
        "missed": [b for b in per_bout if not b["detected"]],
        "per_bout": per_bout,
    }


def summarize(results: Sequence[Dict]) -> Dict:
    """여러 세션 결과 합치기."""
    bouts = sum(r["bouts"] for r in results)
    det = sum(r["detected"] for r in results)
    lat = [x for r in results for x in r["latency_s"]]
    cov = [x for r in results for x in r["coverage"]]
    rel = [x for r in results for x in r["release_s"]]
    fa = [f for r in results for f in r["fa"]]
    other = sum(r["other_min"] for r in results)
    miss = Counter(b["action"] for r in results for b in r["missed"])
    by_bout_action: Dict[str, List[int]] = {}
    for r in results:
        for b in r["per_bout"]:
            by_bout_action.setdefault(b["action"], [0, 0])
            by_bout_action[b["action"]][0] += 1
            by_bout_action[b["action"]][1] += int(b["detected"])
    lag = float(np.mean([r["net_lag_ms"] for r in results])) / 1000.0 if results else 0.0
    return {
        "bouts": bouts,
        "recall": det / bouts if bouts else float("nan"),
        "latency_med_s": float(np.median(lat)) if lat else float("nan"),
        "latency_p90_s": float(np.percentile(lat, 90)) if lat else float("nan"),
        "screen_latency_med_s": (float(np.median(lat)) + SEND_TO_SCREEN_S) if lat else float("nan"),
        "net_lag_s": lag,
        "coverage": float(np.mean(cov)) if cov else float("nan"),
        "dropouts_per_bout": sum(r["dropouts"] for r in results) / bouts if bouts else float("nan"),
        "release_med_s": float(np.median(rel)) if rel else float("nan"),
        "fa_per_10min": len(fa) / max(other, 1e-6) * 10.0,
        "fa_count": len(fa),
        "fa_by_action": Counter(f["action"] for f in fa),
        "missed_by_action": miss,
        "recall_by_action": {k: (v[1], v[0]) for k, v in by_bout_action.items()},
        "other_minutes": other,
    }


def action_name(a: str) -> str:
    return ACTIONS[a].name_ko if a in ACTIONS else a


# ───────────────────────── 빠른 다시 돌리기 (문턱·안정화 조정용) ─────────────────────────
# 특징 추출과 RF 확률은 문턱·안정화 설정과 무관하다. 한 번 저장해 두면 설정만 바꿔 몇 초 만에 다시 채점할 수 있다.

@dataclass
class CachedFrame:
    t_ms: int
    sent_ms: int
    feats: Dict[str, float]
    p_wrench: float


def cache_frames(system: "EngineSystem", session: Session) -> List[CachedFrame]:
    """세션을 한 번 흘리며 판단 시점마다 특징과 RF 렌치 확률(문턱 무시)을 저장."""
    from ..engine.features import DualWindowExtractor
    ext = DualWindowExtractor(calib=system.calib, cfg=system.cfg)
    every = system.cfg.sampling.packets_per_infer
    rows: List[Tuple[int, int, Dict[str, float]]] = []
    for t, pkt in session.received():
        before = ext.packet_count
        if not ext.push_packet(pkt.emg1, pkt.emg2, pkt.slow_frames, seq=pkt.seq):
            continue
        if not ext.ready or (ext.packet_count // every) == (before // every):
            continue
        rows.append((t, pkt.t_ms, ext.extract_dict()))
    if not rows:
        return []
    clf = system.clf
    X = np.asarray([[f[k] for k in clf.feature_names] for _, _, f in rows], dtype=np.float32)
    P = clf.model.predict_proba(X)[:, clf.wrench_idx]
    return [CachedFrame(t, s, f, float(p)) for (t, s, f), p in zip(rows, P)]


def replay(frames: Sequence[CachedFrame], cfg) -> List[Decision]:
    """저장된 프레임에 물리 문턱 + 안정화만 다시 적용."""
    from ..engine.gate import evaluate_physics_gate
    from ..engine.stabilizer import SchmittHysteresisFSM
    fsm = SchmittHysteresisFSM(cfg.hysteresis)
    out: List[Decision] = []
    for fr in frames:
        p = fr.p_wrench if evaluate_physics_gate(fr.feats, cfg.gate).passed else 0.0
        h = fsm.update(p, feats=fr.feats)
        out.append(Decision(fr.t_ms, fr.sent_ms, h.state, p))
    return out


@dataclass
class ScoredSession:
    """채점에 필요한 것만 (프로세스 사이로 가볍게 넘기려고)."""
    name: str
    truths: list
