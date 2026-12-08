"""실시간 판단기: 패킷 → 필터 → 두 창 특징 → 물리 문턱 → Random Forest → 안정화 → 화면 상태.

classifier 없이도 돈다 (step2: 학습 전에 센서·물리 문턱만 확인하는 모드).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Dict, Optional, Sequence

from ..config import WrenchConfig
from .calibration import CalibrationProfile
from .features import DualWindowExtractor
from .gate import GateDecision, evaluate_physics_gate
from .model import WrenchClassifier
from .stabilizer import HysteresisState, SchmittHysteresisFSM


@dataclass(frozen=True)
class InferenceFrame:
    packet_idx: int
    features: Dict[str, float]
    gate: GateDecision
    raw_prob: float               # RF 가 본 렌치 확률 (문턱에서 걸리면 0)
    top_class: str                # RF 1등 클래스 (문턱에서 걸리면 "GATE_REJECT")
    probs: Dict[str, float]       # 클래스별 확률
    hysteresis: HysteresisState
    infer_ms: float

    @property
    def state(self) -> int:
        return self.hysteresis.state

    @property
    def prob_pct(self) -> int:
        return int(round(self.hysteresis.smooth_prob * 100.0))


class WrenchRecognizer:
    def __init__(
        self,
        calib: CalibrationProfile | None = None,
        classifier: Optional[WrenchClassifier] = None,
        cfg: WrenchConfig | None = None,
    ) -> None:
        self.cfg = cfg or WrenchConfig()
        self.calib = calib or CalibrationProfile()
        self.extractor = DualWindowExtractor(calib=self.calib, cfg=self.cfg)
        self.classifier = classifier
        self.fsm = SchmittHysteresisFSM(cfg=self.cfg.hysteresis)

    def reset(self) -> None:
        self.extractor.reset()
        self.fsm.reset()

    def step_packet(
        self,
        emg1_raw: Sequence[float],
        emg2_raw: Sequence[float],
        slow_frames: Sequence[dict],
        seq: Optional[int] = None,
        force_eval: bool = False,
    ) -> Optional[InferenceFrame]:
        """패킷 하나를 넣는다. 판단은 패킷 5개마다(10 Hz) 한 번 나온다. 그 외에는 None."""
        before = self.extractor.packet_count
        if not self.extractor.push_packet(emg1_raw, emg2_raw, slow_frames, seq=seq):
            return None
        if not self.extractor.ready:
            return None

        every = self.cfg.sampling.packets_per_infer
        after = self.extractor.packet_count
        # 메운 패킷 때문에 5의 배수를 건너뛰었어도 판단은 한 번 한다
        crossed = (after // every) != (before // every)
        if not force_eval and not crossed:
            return None

        t0 = time.perf_counter()
        feats = self.extractor.extract_dict()
        gate = evaluate_physics_gate(feats, self.cfg.gate)
        probs: Dict[str, float] = {}

        if not gate.passed:
            raw_prob, top_cls = 0.0, "GATE_REJECT"
        elif self.classifier is not None:
            probs = self.classifier.predict_proba_dict(feats)
            raw_prob = probs.get("WRENCH", 0.0)
            top_cls = max(probs, key=probs.get)
        else:
            raw_prob, top_cls = 1.0, "GATE_PASS"      # 학습 전 미리보기: 문턱만 통과하면 렌치

        hyst = self.fsm.update(raw_prob, feats=feats)
        return InferenceFrame(
            packet_idx=after,
            features=feats,
            gate=gate,
            raw_prob=raw_prob,
            top_class=top_cls,
            probs=probs,
            hysteresis=hyst,
            infer_ms=(time.perf_counter() - t0) * 1000.0,
        )
