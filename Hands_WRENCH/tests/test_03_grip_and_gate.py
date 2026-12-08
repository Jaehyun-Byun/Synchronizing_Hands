"""Test 03 — Grip Features (Thumb-Push N_tip=1) & First-Stage Biomechanical Safety Gate."""

from __future__ import annotations

import unittest

from Hands_WRENCH.config import WrenchConfig
from Hands_WRENCH.engine.calibration import compute_calibration
from Hands_WRENCH.engine.features import DualWindowExtractor
from Hands_WRENCH.engine.gate import evaluate_physics_gate
from Hands_WRENCH.sim.synthetic_bench import SyntheticBench


class TestGripAndPhysicsGate(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = WrenchConfig()
        self.bench = SyntheticBench(seed=101)
        rest = self.bench.generate_scenario("CALIB_REST", 2.0)
        grip = self.bench.generate_scenario("CALIB_GRIP", 3.0)
        self.calib = compute_calibration(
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

    def _run_scenario_features(self, scenario: str, duration_s: float = 2.0):
        ext = DualWindowExtractor(calib=self.calib, cfg=self.cfg)
        for pkt in self.bench.generate_scenario(scenario, duration_s):
            ext.push_packet(pkt.emg1, pkt.emg2, pkt.slow_frames)
        self.assertTrue(ext.ready)
        return ext.extract_dict()

    def test_thumb_push_lateral_grip_passes_gate_despite_ntip_equals_one(self) -> None:
        # ★ Bench Problem #3 verification: index middle-phalanx + thumb push!
        feats = self._run_scenario_features("WRENCH_THUMB_PUSH", duration_s=2.0)
        self.assertEqual(feats["n_tip"], 1.0, "Thumb-push grip should only load thumb fingertip")
        self.assertGreater(feats["fsr_max"], 0.70)
        self.assertGreater(feats["fmg_mean"], 0.50)
        self.assertGreater(feats["emg_cci"], 0.50)
        decision = evaluate_physics_gate(feats, self.cfg.gate)
        self.assertTrue(decision.passed, f"Thumb-push must PASS gate, got: {decision.reason}")

    def test_power_ratchet_and_slow_spanner_both_pass_gate(self) -> None:
        for scen in ("WRENCH_RATCHET", "WRENCH_SLOW_SPANNER"):
            feats = self._run_scenario_features(scen, duration_s=2.0)
            decision = evaluate_physics_gate(feats, self.cfg.gate)
            self.assertTrue(decision.passed, f"{scen} failed gate: {decision.reason}")

    def test_empty_wave_with_severe_emg_artifact_rejected(self) -> None:
        # WAVE_EMPTY injects 320-LSB 6-11 Hz electrode sway + 60 Hz hum; SENIAM filter must kill it!
        feats = self._run_scenario_features("WAVE_EMPTY", duration_s=2.5)
        self.assertLess(feats["emg1_rms"], 0.20, "SENIAM filter failed to strip empty-wave EMG artifact")
        self.assertLess(feats["fsr_max"], 0.15)
        decision = evaluate_physics_gate(feats, self.cfg.gate)
        self.assertFalse(decision.passed, f"Empty wave must be rejected, got: {decision}")

    def test_static_grip_and_idle_rejected_by_gate(self) -> None:
        f_still = self._run_scenario_features("GRIP_STILL", duration_s=2.0)
        d_still = evaluate_physics_gate(f_still, self.cfg.gate)
        self.assertFalse(d_still.passed)
        self.assertIn("STATIC", d_still.reason)

        f_idle = self._run_scenario_features("IDLE", duration_s=2.0)
        d_idle = evaluate_physics_gate(f_idle, self.cfg.gate)
        self.assertFalse(d_idle.passed)
        self.assertIn("IDLE", d_idle.reason)


if __name__ == "__main__":
    unittest.main()
