"""Short-window (0.25 s) multimodal grip & forearm co-contraction features.

Solves Bench Problem #3 (Lateral / Thumb-Push Grip without relocating sensors):
  - When resting a wrench against the index middle phalanx and pushing with the
    thumb, only the thumb fingertip FSR is loaded (N_tip == 1).
  - Instead of hard-coding arbitrary fusion weights (0.45/0.35/0.20) or forcing
    N_tip >= 2, we expose physically interpretable channels directly:
      * fsr_max (captures single-thumb push!) + individual tip_T..P + N_tip + C_tip
      * Forearm FMG mean/max/std (drift-free volumetric muscle pressure, Jiang 2020)
      * SENIAM-filtered flexor/extensor sEMG RMS/MAV/WL + Co-Contraction Index (CCI)
"""

from __future__ import annotations

import math
from typing import Dict, Sequence, Tuple

from ..config import GripConfig
from .calibration import CalibrationProfile, normalize_value


def extract_grip_features(
    emg1_filtered: Sequence[float],
    emg2_filtered: Sequence[float],
    fmg_frames: Sequence[Tuple[float, float, float, float]],
    tip_frames: Sequence[Tuple[float, float, float, float]],
    calib: CalibrationProfile,
    cfg: GripConfig | None = None,
) -> Dict[str, float]:
    """Compute the 17 short-window (0.25 s) grip, FMG, and sEMG co-contraction features."""
    cfg = cfg or GripConfig()

    # ── 1. SENIAM-filtered Forearm sEMG (250 samples @ 1 kHz) ──
    n_e = len(emg1_filtered)
    if n_e > 0:
        raw_mav1 = sum(abs(v) for v in emg1_filtered) / n_e
        raw_mav2 = sum(abs(v) for v in emg2_filtered) / n_e
        raw_rms1 = math.sqrt(sum(v * v for v in emg1_filtered) / n_e)
        raw_rms2 = math.sqrt(sum(v * v for v in emg2_filtered) / n_e)
        if n_e > 1:
            raw_wl1 = sum(abs(emg1_filtered[i] - emg1_filtered[i - 1]) for i in range(1, n_e)) / (n_e - 1)
            raw_wl2 = sum(abs(emg2_filtered[i] - emg2_filtered[i - 1]) for i in range(1, n_e)) / (n_e - 1)
        else:
            raw_wl1 = raw_wl2 = 0.0
    else:
        raw_mav1 = raw_mav2 = raw_rms1 = raw_rms2 = raw_wl1 = raw_wl2 = 0.0

    emg1_rms = normalize_value(raw_rms1, calib.emg_rest[0], calib.emg_grip[0], cfg.min_emg_span, cfg.norm_clip_max)
    emg2_rms = normalize_value(raw_rms2, calib.emg_rest[1], calib.emg_grip[1], cfg.min_emg_span, cfg.norm_clip_max)
    emg1_mav = normalize_value(raw_mav1, calib.emg_rest[0] * 0.8, calib.emg_grip[0] * 0.8, cfg.min_emg_span * 0.8, cfg.norm_clip_max)
    emg2_mav = normalize_value(raw_mav2, calib.emg_rest[1] * 0.8, calib.emg_grip[1] * 0.8, cfg.min_emg_span * 0.8, cfg.norm_clip_max)
    emg_wl = 0.5 * (
        normalize_value(raw_wl1, calib.emg_rest[0] * 0.6, calib.emg_grip[0] * 0.9, cfg.min_emg_span * 0.6, cfg.norm_clip_max)
        + normalize_value(raw_wl2, calib.emg_rest[1] * 0.6, calib.emg_grip[1] * 0.9, cfg.min_emg_span * 0.6, cfg.norm_clip_max)
    )
    emg_ratio = emg1_rms / (emg1_rms + emg2_rms + 1e-6)
    # Co-Contraction Index (CCI): rises when flexors & extensors stiffen wrist together against bolt torque
    hi_emg = max(emg1_rms, emg2_rms)
    lo_emg = min(emg1_rms, emg2_rms)
    emg_cci = (lo_emg / (hi_emg + 0.05)) * min(1.0, hi_emg / 0.25)

    # ── 2. Forearm FMG 4ch (25 frames @ 100 Hz) ──
    n_f = len(fmg_frames)
    if n_f > 0:
        fmg_ch = [
            normalize_value(
                sum(fr[ch] for fr in fmg_frames) / n_f,
                calib.fmg_rest[ch],
                calib.fmg_grip[ch],
                cfg.min_force_span,
                cfg.norm_clip_max,
            )
            for ch in range(4)
        ]
    else:
        fmg_ch = [0.0, 0.0, 0.0, 0.0]

    fmg_mean = sum(fmg_ch) * 0.25
    fmg_max = max(fmg_ch)
    fmg_std = math.sqrt(sum((v - fmg_mean) ** 2 for v in fmg_ch) * 0.25)
    fmg_sum = sum(fmg_ch) + 0.05
    fmg_rel = [v / fmg_sum for v in fmg_ch]

    # ── 3. Fingertip FSR 4ch (Thumb, Index, Middle, Pinky) ──
    n_t = len(tip_frames)
    if n_t > 0:
        tip_ch = [
            normalize_value(
                sum(fr[ch] for fr in tip_frames) / n_t,
                calib.tip_rest[ch],
                calib.tip_grip[ch],
                cfg.min_force_span,
                cfg.norm_clip_max,
            )
            for ch in range(4)
        ]
    else:
        tip_ch = [0.0, 0.0, 0.0, 0.0]

    fsr_max = max(tip_ch)
    tip_sum = sum(tip_ch)
    n_tip = float(sum(1 for v in tip_ch if v > cfg.active_tip_threshold))
    c_tip = (fsr_max / (tip_sum + 1e-6)) if tip_sum > 0.05 else 0.0

    return {
        "tip_T": tip_ch[0],
        "tip_I": tip_ch[1],
        "tip_M": tip_ch[2],
        "tip_P": tip_ch[3],
        "fsr_max": fsr_max,
        "n_tip": n_tip,
        "c_tip": c_tip,
        "fmg1": fmg_ch[0],
        "fmg2": fmg_ch[1],
        "fmg3": fmg_ch[2],
        "fmg4": fmg_ch[3],
        "fmg1_rel": fmg_rel[0],
        "fmg2_rel": fmg_rel[1],
        "fmg3_rel": fmg_rel[2],
        "fmg4_rel": fmg_rel[3],
        "fmg_mean": fmg_mean,
        "fmg_max": fmg_max,
        "fmg_std": fmg_std,
        "emg1_rms": emg1_rms,
        "emg2_rms": emg2_rms,
        "emg1_mav": emg1_mav,
        "emg2_mav": emg2_mav,
        "emg_wl": emg_wl,
        "emg_ratio": emg_ratio,
        "emg_cci": emg_cci,
        "emg_diff": emg1_rms - emg2_rms,
    }
