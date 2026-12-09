"""개인 보정 (2초 힘 빼기 + 3초 꽉 쥐기) → 모든 센서를 0(쉼)~1(꽉 쥠) 으로 맞추는 기준값.

EMG 기준(RMS)은 실시간과 똑같은 필터(20~450 Hz + 60 Hz 노치)를 거친 뒤에 계산한다.
그래야 보정 때 잰 크기와 실시간에 재는 크기가 같은 잣대가 된다.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence, Tuple

from ..config import EmgFilterConfig, GripConfig
from .filters import SeniamEmgFilter


@dataclass
class CalibrationProfile:
    emg_dc: Tuple[float, float] = (2048.0, 2048.0)
    emg_rest: Tuple[float, float] = (8.0, 8.0)
    emg_grip: Tuple[float, float] = (240.0, 200.0)
    fmg_rest: Tuple[float, float, float, float] = (20.0, 20.0, 20.0, 20.0)
    fmg_grip: Tuple[float, float, float, float] = (450.0, 450.0, 450.0, 450.0)
    tip_rest: Tuple[float, float, float, float] = (10.0, 10.0, 10.0, 10.0)
    tip_grip: Tuple[float, float, float, float] = (500.0, 500.0, 500.0, 500.0)
    gyro_bias: Tuple[float, float, float] = (0.0, 0.0, 0.0)

    def to_dict(self) -> dict:
        return {k: list(v) for k, v in asdict(self).items()}

    @classmethod
    def from_dict(cls, data: dict) -> "CalibrationProfile":
        defaults = cls()
        return cls(
            emg_dc=tuple(float(x) for x in data.get("emg_dc", defaults.emg_dc)),
            emg_rest=tuple(float(x) for x in data.get("emg_rest", defaults.emg_rest)),
            emg_grip=tuple(float(x) for x in data.get("emg_grip", defaults.emg_grip)),
            fmg_rest=tuple(float(x) for x in data.get("fmg_rest", defaults.fmg_rest)),
            fmg_grip=tuple(float(x) for x in data.get("fmg_grip", defaults.fmg_grip)),
            tip_rest=tuple(float(x) for x in data.get("tip_rest", defaults.tip_rest)),
            tip_grip=tuple(float(x) for x in data.get("tip_grip", defaults.tip_grip)),
            gyro_bias=tuple(float(x) for x in data.get("gyro_bias", defaults.gyro_bias)),
        )


def normalize_value(val: float, rest: float, grip: float, min_span: float, clip_max: float = 1.5) -> float:
    """Map raw channel value into dimensionless [0.0, clip_max] using personal rest/grip anchors."""
    span = max(grip - rest, min_span)
    normed = (val - rest) / span
    if normed <= 0.0:
        return 0.0
    if normed >= clip_max:
        return clip_max
    return normed


def _rms(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return math.sqrt(sum(v * v for v in values) / len(values))


def _percentile(values: Sequence[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(len(ordered) * q)))
    return float(ordered[idx])


def compute_calibration(
    rest_emg1: Sequence[float],
    rest_emg2: Sequence[float],
    rest_fmg: Sequence[Sequence[float]],
    rest_tip: Sequence[Sequence[float]],
    rest_gyro: Sequence[Sequence[float]],
    grip_emg1: Sequence[float],
    grip_emg2: Sequence[float],
    grip_fmg: Sequence[Sequence[float]],
    grip_tip: Sequence[Sequence[float]],
    emg_hz: float = 1000.0,
    filter_cfg: EmgFilterConfig | None = None,
    grip_cfg: GripConfig | None = None,
) -> CalibrationProfile:
    """Compute a filter-matched CalibrationProfile from rest (2s) and grip (3s) recordings."""
    if not rest_emg1 or not grip_emg1 or not rest_fmg or not grip_fmg:
        raise ValueError("Calibration requires non-empty rest and grip sensor recordings.")

    grip_cfg = grip_cfg or GripConfig()
    dc1 = sum(rest_emg1) / len(rest_emg1)
    dc2 = sum(rest_emg2) / len(rest_emg2)

    # Filter through exact SENIAM chain; discard first 150 ms transient if long enough
    f1 = SeniamEmgFilter(emg_hz, filter_cfg, dc_offset=dc1)
    f2 = SeniamEmgFilter(emg_hz, filter_cfg, dc_offset=dc2)
    rest_e1_f = f1.process_block(rest_emg1)
    rest_e2_f = f2.process_block(rest_emg2)

    warmup_r = min(150, len(rest_e1_f) // 4)
    emg1_rest = _rms(rest_e1_f[warmup_r:])
    emg2_rest = _rms(rest_e2_f[warmup_r:])

    f1.reset()
    f2.reset()
    grip_e1_f = f1.process_block(grip_emg1)
    grip_e2_f = f2.process_block(grip_emg2)
    warmup_g = min(150, len(grip_e1_f) // 4)
    emg1_grip = max(emg1_rest + grip_cfg.min_emg_span, _rms(grip_e1_f[warmup_g:]))
    emg2_grip = max(emg2_rest + grip_cfg.min_emg_span, _rms(grip_e2_f[warmup_g:]))

    fmg_rest = tuple(sum(fr[ch] for fr in rest_fmg) / len(rest_fmg) for ch in range(4))
    tip_rest = tuple(sum(fr[ch] for fr in rest_tip) / len(rest_tip) for ch in range(4))
    gyro_bias = tuple(sum(g[ax] for g in rest_gyro) / len(rest_gyro) for ax in range(3))

    # 90th percentile guards against brief calibration spikes
    fmg_grip = tuple(
        max(fmg_rest[ch] + grip_cfg.min_force_span, _percentile([fr[ch] for fr in grip_fmg], 0.90))
        for ch in range(4)
    )
    tip_grip = tuple(
        max(tip_rest[ch] + grip_cfg.min_force_span, _percentile([fr[ch] for fr in grip_tip], 0.90))
        for ch in range(4)
    )

    return CalibrationProfile(
        emg_dc=(round(dc1, 2), round(dc2, 2)),
        emg_rest=(round(emg1_rest, 3), round(emg2_rest, 3)),
        emg_grip=(round(emg1_grip, 3), round(emg2_grip, 3)),
        fmg_rest=tuple(round(x, 2) for x in fmg_rest),
        fmg_grip=tuple(round(x, 2) for x in fmg_grip),
        tip_rest=tuple(round(x, 2) for x in tip_rest),
        tip_grip=tuple(round(x, 2) for x in tip_grip),
        gyro_bias=tuple(round(x, 4) for x in gyro_bias),
    )


def calibration_from_packets(rest_packets, grip_packets, cfg=None) -> CalibrationProfile:
    """SensorPacket 목록 두 개(힘 빼기, 꽉 쥐기)로 보정값을 만든다."""
    from ..config import WrenchConfig
    cfg = cfg or WrenchConfig()
    rest = list(rest_packets)
    grip = list(grip_packets)
    frames = lambda pk, key: [fr[key] for p in pk for fr in p.slow_frames]
    return compute_calibration(
        rest_emg1=[v for p in rest for v in p.emg1],
        rest_emg2=[v for p in rest for v in p.emg2],
        rest_fmg=frames(rest, "fmg"),
        rest_tip=frames(rest, "tip"),
        rest_gyro=frames(rest, "gyro_dps"),
        grip_emg1=[v for p in grip for v in p.emg1],
        grip_emg2=[v for p in grip for v in p.emg2],
        grip_fmg=frames(grip, "fmg"),
        grip_tip=frames(grip, "tip"),
        emg_hz=cfg.sampling.emg_hz,
        filter_cfg=cfg.emg_filter,
        grip_cfg=cfg.grip,
    )


def save_calibration(path: Path, profile: CalibrationProfile) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")


def load_calibration(path: Path) -> CalibrationProfile:
    if not path.exists():
        return CalibrationProfile()
    data = json.loads(path.read_text(encoding="utf-8"))
    return CalibrationProfile.from_dict(data)
