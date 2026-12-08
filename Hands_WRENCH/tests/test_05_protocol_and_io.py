"""Test 05 — Binary UDP Protocol ('W1' 146B / 'WR' 10B) & JSONL Recorder/Replayer."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from Hands_WRENCH.engine.features import DualWindowExtractor
from Hands_WRENCH.link.packets import (
    RESULT_STRUCT,
    SENSOR_STRUCT,
    STATE_WRENCH,
    pack_result_packet,
    pack_sensor_packet,
    parse_result_packet,
    parse_sensor_packet,
)
from Hands_WRENCH.link.recording import PacketRecorder, PacketReplayer
from Hands_WRENCH.sim.synthetic_bench import SyntheticBench


class TestProtocolAndRecorder(unittest.TestCase):
    def test_w1_sensor_packet_binary_roundtrip_signed_values(self) -> None:
        emg1 = [2000 + i * 5 for i in range(20)]
        emg2 = [2100 - i * 4 for i in range(20)]
        frames = [
            {"fmg": (120, 240, 360, 480), "tip": (510, 12, 15, 9), "acc_g": (-0.75, 0.25, 1.0), "gyro_dps": (-185.5, 92.25, -40.0)},
            {"fmg": (130, 250, 350, 470), "tip": (520, 14, 16, 10), "acc_g": (0.50, -0.50, 0.95), "gyro_dps": (140.0, -210.5, 12.5)},
        ]
        raw = pack_sensor_packet(seq=4321, t_ms=987654, emg1=emg1, emg2=emg2, slow_frames=frames)
        self.assertEqual(len(raw), 146)
        self.assertEqual(len(raw), SENSOR_STRUCT.size)

        pkt = parse_sensor_packet(raw)
        self.assertEqual(pkt.seq, 4321)
        self.assertEqual(pkt.t_ms, 987654)
        self.assertEqual(list(pkt.emg1), emg1)
        self.assertEqual(list(pkt.emg2), emg2)
        self.assertAlmostEqual(pkt.slow_frames[0]["gyro_dps"][0], -185.5, delta=0.05)
        self.assertAlmostEqual(pkt.slow_frames[1]["gyro_dps"][1], -210.5, delta=0.05)
        self.assertAlmostEqual(pkt.slow_frames[0]["acc_g"][0], -0.75, delta=0.002)

    def test_wr_result_packet_roundtrip(self) -> None:
        raw = pack_result_packet(state=STATE_WRENCH, prob_pct=87, ring=1, flags=3, t_ms=55555)
        self.assertEqual(len(raw), 10)
        self.assertEqual(len(raw), RESULT_STRUCT.size)
        state, prob, ring, flags, t_ms = parse_result_packet(raw)
        self.assertEqual((state, prob, ring, flags, t_ms), (STATE_WRENCH, 87, 1, 3, 55555))

    def test_recorder_replayer_deterministic_features(self) -> None:
        bench = SyntheticBench(seed=55)
        pkts = bench.generate_scenario("WRENCH_THUMB_PUSH", duration_s=2.0)

        ext_live = DualWindowExtractor()
        for p in pkts:
            ext_live.push_packet(p.emg1, p.emg2, p.slow_frames)
        vec_live = ext_live.extract_vector()

        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "session.jsonl"
            with PacketRecorder(log_path) as rec:
                for p in pkts:
                    rec.write(p, label="WRENCH", sublabel="wrench_thumb_push", block_id=1)

            ext_replay = DualWindowExtractor()
            for p, lbl, sub, bid in PacketReplayer(log_path):
                self.assertEqual((lbl, sub, bid), ("WRENCH", "wrench_thumb_push", 1))
                ext_replay.push_packet(p.emg1, p.emg2, p.slow_frames)
            vec_replay = ext_replay.extract_vector()

        for a, b in zip(vec_live, vec_replay):
            self.assertAlmostEqual(a, b, delta=1e-3)


if __name__ == "__main__":
    unittest.main()
