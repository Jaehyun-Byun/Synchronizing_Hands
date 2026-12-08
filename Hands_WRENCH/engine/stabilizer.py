"""EMA probability smoother & asymmetric Schmitt-trigger hysteresis FSM.

Solves Bench Problem #5 (Re-gripping Flicker):
  - Strict entry (p_smooth >= 0.65 for 3 consecutive 10 Hz frames = 0.3 s)
    rejects transient 1-frame noise spikes.
  - Sticky exit (p_smooth < 0.35 for 5 consecutive frames = 0.5 s) rides cleanly
    through 0.3-0.4 s spanner repositioning / stroke-reversal dead-zones.
  - Optional fast-release exits cleanly when the user fully lets go of the tool
    and holds the hand still.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional

from ..config import HysteresisConfig

STATE_IDLE = 0
STATE_WRENCH = 1


@dataclass(frozen=True)
class HysteresisState:
    state: int
    raw_prob: float
    smooth_prob: float
    enter_streak: int
    exit_streak: int
    transition: str  # "", "ENTER_WRENCH", "EXIT_HYSTERESIS", "EXIT_FAST_RELEASE"


class SchmittHysteresisFSM:
    """Two-state asymmetric hysteresis state machine operating at 10 Hz."""

    def __init__(self, cfg: HysteresisConfig | None = None) -> None:
        self.cfg = cfg or HysteresisConfig()
        self._state: int = STATE_IDLE
        self._smooth_prob: float = 0.0
        self._initialized: bool = False
        self._enter_streak: int = 0
        self._exit_streak: int = 0
        self._release_streak: int = 0

    def reset(self) -> None:
        self._state = STATE_IDLE
        self._smooth_prob = 0.0
        self._initialized = False
        self._enter_streak = 0
        self._exit_streak = 0
        self._release_streak = 0

    @property
    def state(self) -> int:
        return self._state

    @property
    def smooth_prob(self) -> float:
        return self._smooth_prob

    def update(
        self,
        raw_prob: float,
        feats: Optional[Mapping[str, float]] = None,
    ) -> HysteresisState:
        cfg = self.cfg
        p = max(0.0, min(1.0, float(raw_prob)))
        if not self._initialized:
            self._smooth_prob = p
            self._initialized = True
        else:
            self._smooth_prob = cfg.ema_alpha * p + (1.0 - cfg.ema_alpha) * self._smooth_prob

        transition = ""

        if self._state == STATE_IDLE:
            self._exit_streak = 0
            self._release_streak = 0
            if self._smooth_prob >= cfg.enter_prob:
                self._enter_streak += 1
                if self._enter_streak >= cfg.enter_frames:
                    self._state = STATE_WRENCH
                    self._enter_streak = 0
                    transition = "ENTER_WRENCH"
            else:
                self._enter_streak = 0
        else:
            self._enter_streak = 0
            if self._smooth_prob < cfg.exit_prob:
                self._exit_streak += 1
            else:
                self._exit_streak = 0

            # Fast release check: tool completely released AND hand still
            if feats is not None:
                released_and_still = (
                    float(feats.get("fsr_max", 0.0)) < cfg.fast_release_fsr_max
                    and float(feats.get("fmg_mean", 0.0)) < cfg.fast_release_fmg_mean
                    and float(feats.get("gyro_rms", 0.0)) < cfg.fast_release_gyro_dps
                )
                self._release_streak = (self._release_streak + 1) if released_and_still else 0
            else:
                self._release_streak = 0

            if self._release_streak >= cfg.fast_release_frames:
                self._state = STATE_IDLE
                self._exit_streak = 0
                self._release_streak = 0
                transition = "EXIT_FAST_RELEASE"
            elif self._exit_streak >= cfg.exit_frames:
                self._state = STATE_IDLE
                self._exit_streak = 0
                self._release_streak = 0
                transition = "EXIT_HYSTERESIS"

        return HysteresisState(
            state=self._state,
            raw_prob=p,
            smooth_prob=self._smooth_prob,
            enter_streak=self._enter_streak,
            exit_streak=self._exit_streak,
            transition=transition,
        )
