"""SENIAM-compliant real-time sEMG signal conditioning filters.

Implements stateful Direct-Form-II-Transposed 2nd-order biquad IIR sections in
pure Python (zero SciPy dependency) for 1 kHz surface EMG streams:
  1. 20 Hz 2nd-order Butterworth HPF (12 dB/oct) — removes skin/electrode motion
     artifacts during dynamic arm motion (De Luca et al., J. Biomech. 2010).
  2. 450 Hz 2nd-order Butterworth LPF — suppresses high-frequency ADC/EMI noise
     below the 500 Hz Nyquist frequency.
  3. 60 Hz narrow IIR Notch (Q=20) — suppresses Korean AC mains hum while keeping
     adjacent physiological sEMG power intact.
"""

from __future__ import annotations

import math
from typing import Iterable, List, Sequence, Tuple

from ..config import EmgFilterConfig


class BiquadFilter:
    """Single 2nd-order IIR biquad section (Direct Form II Transposed)."""

    __slots__ = ("b0", "b1", "b2", "a1", "a2", "_z1", "_z2")

    def __init__(self, b0: float, b1: float, b2: float, a0: float, a1: float, a2: float) -> None:
        inv_a0 = 1.0 / a0
        self.b0 = b0 * inv_a0
        self.b1 = b1 * inv_a0
        self.b2 = b2 * inv_a0
        self.a1 = a1 * inv_a0
        self.a2 = a2 * inv_a0
        self._z1 = 0.0
        self._z2 = 0.0

    @classmethod
    def butterworth_highpass(cls, cutoff_hz: float, fs_hz: float, q: float = 0.7071067811865476) -> "BiquadFilter":
        w0 = 2.0 * math.pi * cutoff_hz / fs_hz
        cw = math.cos(w0)
        sw = math.sin(w0)
        alpha = sw / (2.0 * q)
        b0 = 0.5 * (1.0 + cw)
        b1 = -(1.0 + cw)
        b2 = 0.5 * (1.0 + cw)
        a0 = 1.0 + alpha
        a1 = -2.0 * cw
        a2 = 1.0 - alpha
        return cls(b0, b1, b2, a0, a1, a2)

    @classmethod
    def butterworth_lowpass(cls, cutoff_hz: float, fs_hz: float) -> "BiquadFilter":
        w0 = 2.0 * math.pi * cutoff_hz / fs_hz
        cw = math.cos(w0)
        sw = math.sin(w0)
        alpha = sw / math.sqrt(2.0)
        b0 = 0.5 * (1.0 - cw)
        b1 = 1.0 - cw
        b2 = 0.5 * (1.0 - cw)
        a0 = 1.0 + alpha
        a1 = -2.0 * cw
        a2 = 1.0 - alpha
        return cls(b0, b1, b2, a0, a1, a2)

    @classmethod
    def notch(cls, center_hz: float, fs_hz: float, q: float = 20.0) -> "BiquadFilter":
        w0 = 2.0 * math.pi * center_hz / fs_hz
        cw = math.cos(w0)
        sw = math.sin(w0)
        alpha = sw / (2.0 * q)
        return cls(1.0, -2.0 * cw, 1.0, 1.0 + alpha, -2.0 * cw, 1.0 - alpha)

    def reset(self) -> None:
        self._z1 = 0.0
        self._z2 = 0.0

    def process_sample(self, x: float) -> float:
        y = self.b0 * x + self._z1
        self._z1 = self.b1 * x - self.a1 * y + self._z2
        self._z2 = self.b2 * x - self.a2 * y
        return y

    def process_block(self, samples: Iterable[float]) -> List[float]:
        b0, b1, b2, a1, a2 = self.b0, self.b1, self.b2, self.a1, self.a2
        z1, z2 = self._z1, self._z2
        out: List[float] = []
        for x in samples:
            y = b0 * x + z1
            z1 = b1 * x - a1 * y + z2
            z2 = b2 * x - a2 * y
            out.append(y)
        self._z1, self._z2 = z1, z2
        return out


class SeniamEmgFilter:
    """Single-channel SENIAM sEMG filter chain (DC subtract -> HPF 20Hz -> LPF 450Hz -> Notch 60Hz)."""

    def __init__(
        self,
        fs_hz: float = 1000.0,
        cfg: EmgFilterConfig | None = None,
        dc_offset: float = 2048.0,
    ) -> None:
        cfg = cfg or EmgFilterConfig()
        self.fs_hz = fs_hz
        self.cfg = cfg
        self.dc_offset = float(dc_offset)
        # True maximally-flat 4th-order Butterworth HPF (24 dB/oct) crushes 0-15 Hz electrode sway
        self._stages: Tuple[BiquadFilter, ...] = (
            BiquadFilter.butterworth_highpass(cfg.highpass_hz, fs_hz, q=0.541196100146197),
            BiquadFilter.butterworth_highpass(cfg.highpass_hz, fs_hz, q=1.3065629648763766),
            BiquadFilter.butterworth_lowpass(cfg.lowpass_hz, fs_hz),
            BiquadFilter.notch(cfg.notch_hz, fs_hz, cfg.notch_q),
        )

    def set_dc_offset(self, dc_offset: float) -> None:
        self.dc_offset = float(dc_offset)

    def reset(self) -> None:
        for st in self._stages:
            st.reset()

    def process_block(self, raw_samples: Sequence[float]) -> List[float]:
        dc = self.dc_offset
        sig = [float(v) - dc for v in raw_samples]
        for st in self._stages:
            sig = st.process_block(sig)
        return sig


class DualEmgConditioner:
    """Independent stateful SENIAM filter pair for forearm flexor (EMG1) and extensor (EMG2)."""

    def __init__(
        self,
        fs_hz: float = 1000.0,
        cfg: EmgFilterConfig | None = None,
        dc_offsets: Tuple[float, float] = (2048.0, 2048.0),
    ) -> None:
        self.ch1 = SeniamEmgFilter(fs_hz, cfg, dc_offsets[0])
        self.ch2 = SeniamEmgFilter(fs_hz, cfg, dc_offsets[1])

    def set_dc_offsets(self, dc1: float, dc2: float) -> None:
        self.ch1.set_dc_offset(dc1)
        self.ch2.set_dc_offset(dc2)

    def reset(self) -> None:
        self.ch1.reset()
        self.ch2.reset()

    def process_pair(
        self,
        emg1_raw: Sequence[float],
        emg2_raw: Sequence[float],
    ) -> Tuple[List[float], List[float]]:
        return self.ch1.process_block(emg1_raw), self.ch2.process_block(emg2_raw)
