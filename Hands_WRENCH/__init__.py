"""Hands_WRENCH — Bottom-up, modular real-time wrench-turning recognition engine.

Designed around five field-verified physical constraints:
  1. SENIAM sEMG conditioning (20-450 Hz Butterworth + 60 Hz notch) + 5s calibration
  2. 3D PCA uniaxial rotation projection (u1, R_uni) + 1.50 s Hann window + GAR
  3. 0.25 s grip window combining fsr_max (thumb-push robust!), FMG, and EMG CCI
  4. Relaxed biomechanical safety gate + 100-tree Random Forest (multi-grip OR branches)
  5. EMA smoothing + asymmetric Schmitt-trigger hysteresis (zero re-grip flicker)
"""

from .config import WrenchConfig

__all__ = ["WrenchConfig"]
