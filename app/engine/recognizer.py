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
from .stabilizer import HysteresisState, MultiClassStabilizer, SchmittHysteresisFSM


@dataclass(frozen=True)
class InferenceFrame:
    packet_idx: int
    features: Dict[str, float]
    gate: GateDecision
    raw_prob: float               # RF 확률 (이진: WRENCH, 다중: 1등 동작 확률)
    top_class: str                # RF 1등 클래스 (문턱에서 걸리면 "GATE_REJECT")
    probs: Dict[str, float]       # 클래스별 확률 (다중 모드는 EMA 스무딩 반영)
    hysteresis: HysteresisState
    infer_ms: float
    active_class: str = ""        # 다중 분류 안정화 확정 클래스 (빈 문자열 = 기존 이진 모드)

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
        self.mc_fsm = MultiClassStabilizer(cfg=self.cfg.hysteresis)

    def reset(self) -> None:
        self.extractor.reset()
        self.fsm.reset()
        self.mc_fsm.reset()

    def _is_multiclass(self) -> bool:
        if self.classifier is not None:
            return "WRENCH" not in self.classifier.classes
        return "WRENCH" not in self.cfg.model.classes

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

        # ── 다중 동작 시연 모드 (demo7: 7동작 직접 분류 + 클래스별 히스테리시스) ──
        if self._is_multiclass():
            gate = GateDecision(passed=True, grip_ok=True, motion_ok=True, reason="MULTICLASS")
            if self.classifier is not None:
                raw_probs = self.classifier.predict_proba_dict(feats)
                mc = self.mc_fsm.update(raw_probs)
                act_cls = mc.active_class
                st_int = 0 if act_cls == "IDLE" else 1
                hyst = HysteresisState(
                    state=st_int,
                    raw_prob=mc.top_prob,
                    smooth_prob=mc.active_prob if act_cls != "IDLE" else mc.top_prob,
                    enter_streak=mc.switch_streak,
                    exit_streak=mc.exit_streak,
                    transition=mc.transition,
                )
                return InferenceFrame(
                    packet_idx=after,
                    features=feats,
                    gate=gate,
                    raw_prob=mc.top_prob,
                    top_class=mc.top_class,
                    probs=mc.smooth_probs,
                    hysteresis=hyst,
                    infer_ms=(time.perf_counter() - t0) * 1000.0,
                    active_class=act_cls,
                )
            # 학습 전 다중 모드 대기
            hyst = HysteresisState(state=0, raw_prob=0.0, smooth_prob=0.0, enter_streak=0, exit_streak=0, transition="")
            return InferenceFrame(
                packet_idx=after,
                features=feats,
                gate=gate,
                raw_prob=0.0,
                top_class="IDLE",
                probs={"IDLE": 1.0},
                hysteresis=hyst,
                infer_ms=(time.perf_counter() - t0) * 1000.0,
                active_class="IDLE",
            )

        # ── 기존 이진 렌치 모드 (v2 / v3) ──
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
            active_class="",
        )
