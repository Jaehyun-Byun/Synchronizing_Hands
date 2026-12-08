"""Test 04 — EMA + Asymmetric Schmitt-Trigger Hysteresis FSM (Zero Re-Grip Flicker)."""

from __future__ import annotations

import unittest

from Hands_WRENCH.config import HysteresisConfig
from Hands_WRENCH.engine.stabilizer import STATE_IDLE, STATE_WRENCH, SchmittHysteresisFSM


class TestSchmittHysteresis(unittest.TestCase):
    def test_transient_1_and_2_frame_spikes_ignored(self) -> None:
        fsm = SchmittHysteresisFSM(HysteresisConfig())
        for p in (0.05, 0.05, 0.95, 0.05, 0.95, 0.95, 0.05):
            st = fsm.update(p)
            self.assertEqual(st.state, STATE_IDLE)

    def test_strict_3_frame_entry_triggers_wrench(self) -> None:
        fsm = SchmittHysteresisFSM(HysteresisConfig())
        fsm.update(0.0)
        # 3 sustained high frames -> enters WRENCH
        states = [fsm.update(0.90).state for _ in range(4)]
        self.assertEqual(states[-1], STATE_WRENCH)

    def test_04s_spanner_regrip_dip_causes_zero_flicker(self) -> None:
        fsm = SchmittHysteresisFSM(HysteresisConfig())
        for _ in range(5):
            fsm.update(0.90)
        self.assertEqual(fsm.state, STATE_WRENCH)

        # Simulate a 0.4 s (4-frame) spanner re-grip pause where probability dips to 0.20
        for _ in range(4):
            st = fsm.update(0.20)
            self.assertEqual(st.state, STATE_WRENCH, "Flickered to IDLE during 0.4s re-grip dip!")

        # Resume turning -> stays smoothly in WRENCH with 0 transitions
        st = fsm.update(0.85)
        self.assertEqual(st.state, STATE_WRENCH)
        self.assertEqual(st.transition, "")

    def test_sustained_low_prob_or_fast_hand_release_exits_cleanly(self) -> None:
        # 1) Normal hysteresis exit after 5 consecutive frames < 0.35
        fsm = SchmittHysteresisFSM(HysteresisConfig())
        for _ in range(5):
            fsm.update(0.90)
        exited = False
        for _ in range(8):
            st = fsm.update(0.05)
            if st.transition == "EXIT_HYSTERESIS":
                exited = True
                break
        self.assertTrue(exited)
        self.assertEqual(fsm.state, STATE_IDLE)

        # 2) Fast release when hand opens and stays still even if prob lingers around 0.45
        fsm.reset()
        for _ in range(5):
            fsm.update(0.90)
        still_feats = {"fsr_max": 0.02, "fmg_mean": 0.04, "gyro_rms": 2.0}
        fast_exited = False
        for _ in range(5):
            st = fsm.update(0.45, feats=still_feats)
            if st.transition == "EXIT_FAST_RELEASE":
                fast_exited = True
                break
        self.assertTrue(fast_exited)
        self.assertEqual(fsm.state, STATE_IDLE)


if __name__ == "__main__":
    unittest.main()
