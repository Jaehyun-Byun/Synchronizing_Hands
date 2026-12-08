"""Test 02 — 3D PCA Rotation Invariance, Uniaxiality R_uni, Slow Spanner, and Impact GAR."""

from __future__ import annotations

import math
import unittest

from Hands_WRENCH.engine.motion import eigen_3x3_symmetric, extract_kinematics_features
from Hands_WRENCH.sim.synthetic_bench import SyntheticBench


def _make_uniaxial_gyro(axis, freq_hz: float, amp_dps: float, duration_s: float = 1.5, fs_hz: float = 100.0):
    norm = math.sqrt(sum(c * c for c in axis))
    u = tuple(c / norm for c in axis)
    n = int(round(duration_s * fs_hz))
    return [
        tuple(amp_dps * math.sin(2.0 * math.pi * freq_hz * i / fs_hz) * c for c in u)
        for i in range(n)
    ]


class TestKinematics3DPCA(unittest.TestCase):
    def test_exact_3x3_eigensolver_diagonal_axis(self) -> None:
        # Rank-1 outer product 100 * u u^T for u = (1, 1, 1)/sqrt(3)
        u = (1.0 / math.sqrt(3.0),) * 3
        mat = [[100.0 * u[i] * u[j] for j in range(3)] for i in range(3)]
        (l1, l2, l3), u1 = eigen_3x3_symmetric(mat)
        self.assertAlmostEqual(l1, 100.0, places=5)
        self.assertAlmostEqual(l2, 0.0, places=5)
        self.assertAlmostEqual(l3, 0.0, places=5)
        dot = abs(sum(a * b for a, b in zip(u, u1)))
        self.assertAlmostEqual(dot, 1.0, places=6)

    def test_3d_bolt_tilt_invariance(self) -> None:
        # Same physical turning on Z-axis vs 45-deg diagonal vs arbitrary skewed axis
        acc_still = [(0.0, 0.0, 1.0)] * 150
        f_z = extract_kinematics_features(_make_uniaxial_gyro((0, 0, 1), 1.33, 120.0), acc_still)
        f_diag = extract_kinematics_features(_make_uniaxial_gyro((1, 1, 1), 1.33, 120.0), acc_still)
        f_skew = extract_kinematics_features(_make_uniaxial_gyro((0.3, -0.7, 0.65), 1.33, 120.0), acc_still)

        for other in (f_diag, f_skew):
            self.assertAlmostEqual(f_z["gyro_dom_rms"], other["gyro_dom_rms"], delta=0.5)
            self.assertAlmostEqual(f_z["theta_deg"], other["theta_deg"], delta=0.5)
            self.assertAlmostEqual(f_z["e_rot"], other["e_rot"], delta=0.01)
            self.assertGreater(other["r_uni"], 0.99)

    def test_uniaxiality_separates_wrench_from_chaotic_wave(self) -> None:
        bench = SyntheticBench(seed=22, gyro_bias=(0.0, 0.0, 0.0))
        w_pkts = bench.generate_scenario("WRENCH_RATCHET", 1.5, bolt_axis=(0.4, 0.6, 0.7))
        v_pkts = bench.generate_scenario("WAVE_EMPTY", 1.5)

        w_feats = extract_kinematics_features(
            [fr["gyro_dps"] for p in w_pkts for fr in p.slow_frames],
            [fr["acc_g"] for p in w_pkts for fr in p.slow_frames],
        )
        v_feats = extract_kinematics_features(
            [fr["gyro_dps"] for p in v_pkts for fr in p.slow_frames],
            [fr["acc_g"] for p in v_pkts for fr in p.slow_frames],
        )
        self.assertGreater(w_feats["r_uni"], 0.88)
        self.assertLess(v_feats["r_uni"], 0.68)

    def test_slow_unidirectional_spanner_detected_without_zero_crossings(self) -> None:
        # 1.5 s slow unidirectional tightening stroke (0 zero crossings!)
        u = (0.6, 0.8, 0.0)
        gyro = [
            (70.0 * math.sin(math.pi * i / 150.0) * u[0], 70.0 * math.sin(math.pi * i / 150.0) * u[1], 0.0)
            for i in range(150)
        ]
        feats = extract_kinematics_features(gyro, [(0.0, 0.0, 1.0)] * 150)
        self.assertEqual(feats["zc_omega"], 0.0)
        self.assertGreater(feats["theta_deg"], 60.0)
        self.assertGreater(feats["r_uni"], 0.99)

    def test_gar_separates_wrench_rotation_from_hammer_impact(self) -> None:
        bench = SyntheticBench(seed=33, gyro_bias=(0.0, 0.0, 0.0))
        w_pkts = bench.generate_scenario("WRENCH_RATCHET", 1.5)
        h_pkts = bench.generate_scenario("OTHER_TOOL_HAMMER", 1.5)

        w_f = extract_kinematics_features(
            [fr["gyro_dps"] for p in w_pkts for fr in p.slow_frames],
            [fr["acc_g"] for p in w_pkts for fr in p.slow_frames],
        )
        h_f = extract_kinematics_features(
            [fr["gyro_dps"] for p in h_pkts for fr in p.slow_frames],
            [fr["acc_g"] for p in h_pkts for fr in p.slow_frames],
        )
        self.assertGreater(w_f["gar"], h_f["gar"] * 3.0)
        self.assertGreater(h_f["acc_dyn_rms"], w_f["acc_dyn_rms"] * 3.0)


if __name__ == "__main__":
    unittest.main()
