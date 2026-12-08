"""Test 01 — SENIAM sEMG Biquad Filter (20-450 Hz Butterworth + 60 Hz Notch) & Calibration."""

from __future__ import annotations

import math
import unittest

from Hands_WRENCH.engine.calibration import compute_calibration
from Hands_WRENCH.engine.filters import SeniamEmgFilter
from Hands_WRENCH.sim.synthetic_bench import SyntheticBench


def _rms(vals) -> float:
    return math.sqrt(sum(v * v for v in vals) / len(vals))


def _sine(freq_hz: float, amp: float, duration_s: float = 2.0, fs_hz: float = 1000.0, dc: float = 2048.0):
    n = int(round(duration_s * fs_hz))
    return [dc + amp * math.sin(2.0 * math.pi * freq_hz * i / fs_hz) for i in range(n)]


class TestSeniamEmgFilters(unittest.TestCase):
    def test_60hz_ac_hum_strong_attenuation(self) -> None:
        sig = _sine(60.0, amp=300.0, duration_s=2.0)
        flt = SeniamEmgFilter(fs_hz=1000.0, dc_offset=2048.0)
        out = flt.process_block(sig)[400:]  # steady state after 0.4 s
        in_rms = _rms([x - 2048.0 for x in sig[400:]])
        out_rms = _rms(out)
        atten_db = 20.0 * math.log10(max(out_rms, 1e-9) / in_rms)
        self.assertLess(atten_db, -25.0, f"Expected >25 dB 60Hz attenuation, got {atten_db:.1f} dB")

    def test_low_freq_motion_artifact_rejection(self) -> None:
        # De Luca (2010): 5 Hz skin/cable sway must be heavily attenuated by 20 Hz HPF
        sig = _sine(5.0, amp=400.0, duration_s=2.0)
        flt = SeniamEmgFilter(fs_hz=1000.0, dc_offset=2048.0)
        out = flt.process_block(sig)[400:]
        in_rms = _rms([x - 2048.0 for x in sig[400:]])
        out_rms = _rms(out)
        atten_db = 20.0 * math.log10(max(out_rms, 1e-9) / in_rms)
        self.assertLess(atten_db, -20.0, f"Expected >20 dB 5Hz attenuation, got {atten_db:.1f} dB")

    def test_physiological_120hz_passband_preserved(self) -> None:
        sig = _sine(120.0, amp=200.0, duration_s=2.0)
        flt = SeniamEmgFilter(fs_hz=1000.0, dc_offset=2048.0)
        out = flt.process_block(sig)[400:]
        in_rms = _rms([x - 2048.0 for x in sig[400:]])
        out_rms = _rms(out)
        gain = out_rms / in_rms
        self.assertGreater(gain, 0.92, f"Expected >92% passband gain at 120 Hz, got {gain:.3f}")

    def test_streaming_20sample_chunks_bit_exact(self) -> None:
        sig = _sine(110.0, amp=180.0, duration_s=0.6)
        f_batch = SeniamEmgFilter(fs_hz=1000.0, dc_offset=2048.0)
        out_batch = f_batch.process_block(sig)

        f_stream = SeniamEmgFilter(fs_hz=1000.0, dc_offset=2048.0)
        out_stream = []
        for i in range(0, len(sig), 20):
            out_stream.extend(f_stream.process_block(sig[i : i + 20]))

        max_diff = max(abs(a - b) for a, b in zip(out_batch, out_stream))
        self.assertLess(max_diff, 1e-12)

    def test_calibration_rejects_60hz_hum_in_rest_baseline(self) -> None:
        bench = SyntheticBench(seed=11, ac_hum_amp=85.0)  # heavy 60 Hz hum!
        rest = bench.generate_scenario("CALIB_REST", 2.0)
        grip = bench.generate_scenario("CALIB_GRIP", 3.0)
        profile = compute_calibration(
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
        # Without 60 Hz notch, 85-amp hum alone would push emg_rest > 60; with notch it stays < 18
        self.assertLess(profile.emg_rest[0], 18.0)
        self.assertGreater(profile.emg_grip[0], profile.emg_rest[0] * 4.0)


if __name__ == "__main__":
    unittest.main()
