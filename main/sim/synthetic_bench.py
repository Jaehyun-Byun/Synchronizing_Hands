"""Physically grounded 16-channel synthetic bench simulator.

Models realistic hardware physics so every module can be stress-tested BEFORE
connecting a real Pico, including all five field failure modes:
  1. 60 Hz AC hum & 5-12 Hz EMG motion artifact during empty-hand arm waves
  2. Arbitrary 3D tilted bolt rotation axis (45-deg / diagonal orientation)
  3. Slow high-torque spanner turning with 0.35 s re-grip pauses
  4. Lateral / thumb-push wrenching (index middle-phalanx support -> N_tip == 1!)
  5. Hammering / impulsive impact tool (high linear accel, multi-axis swing)
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

import numpy as np

from ..link.packets import SensorPacket


@dataclass(frozen=True)
class ScenarioSpec:
    name: str
    label: str
    sublabel: str
    duration_s: float
    bolt_axis: Tuple[float, float, float] = (0.0, 0.0, 1.0)


def _unit_vec(v: Tuple[float, float, float]) -> Tuple[float, float, float]:
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / n, v[1] / n, v[2] / n)


class SyntheticBench:
    """Generates deterministic 50 Hz 16-channel SensorPacket streams with realistic noise."""

    def __init__(
        self,
        seed: int = 42,
        emg_dc: Tuple[float, float] = (2048.0, 2048.0),
        gyro_bias: Tuple[float, float, float] = (1.8, -1.2, 0.7),
        ac_hum_amp: float = 42.0,
    ) -> None:
        self.rng = random.Random(seed)
        self.emg_dc = emg_dc
        self.gyro_bias = gyro_bias
        self.ac_hum_amp = ac_hum_amp
        self._seq = 0
        self._t_s = 0.0

    def _emg_burst(self, t_s: float, phys_amp: float, motion_art_amp: float = 0.0) -> float:
        """Synthesize physiological sEMG (70-220 Hz broadband) + 60 Hz AC hum + 0-15 Hz motion artifact."""
        # Physiological sEMG modeled as broadband multi-tone + band-limited noise feel
        phys = phys_amp * (
            0.45 * math.sin(2.0 * math.pi * 88.0 * t_s + self.rng.uniform(-0.3, 0.3))
            + 0.35 * math.sin(2.0 * math.pi * 143.0 * t_s + self.rng.uniform(-0.3, 0.3))
            + 0.25 * math.sin(2.0 * math.pi * 217.0 * t_s)
            + 0.40 * self.rng.gauss(0.0, 0.5)
        )
        hum = self.ac_hum_amp * math.sin(2.0 * math.pi * 60.0 * t_s)
        art = motion_art_amp * (
            0.7 * math.sin(2.0 * math.pi * 6.5 * t_s) + 0.4 * math.sin(2.0 * math.pi * 11.0 * t_s)
        )
        return phys + hum + art + self.rng.gauss(0.0, 5.0)

    def generate_scenario(
        self,
        scenario: str,
        duration_s: float,
        bolt_axis: Tuple[float, float, float] = (0.577, 0.577, 0.577),
        extra_regrip_gap_s: float = 0.0,
    ) -> List[SensorPacket]:
        """Generate `duration_s` seconds of 50 Hz packets for a named physical scenario.

        Supported scenarios:
          - 'CALIB_REST'          : Quiet rest (2-3 s) for calibration baseline
          - 'CALIB_GRIP'          : Steady full-finger grip (3 s) for calibration span
          - 'IDLE'                : Relaxed hand with AC hum & gyro drift
          - 'WRENCH_RATCHET'      : Fast back-and-forth ratcheting (~1.3 Hz) on tilted 3D axis
          - 'WRENCH_SLOW_SPANNER' : Slow stiff-bolt pull (~0.45 Hz) + brief re-grip pause
          - 'WRENCH_THUMB_PUSH'   : Index middle-phalanx support + thumb-only push (N_tip == 1!)
          - 'GRIP_STILL'          : Static press / hold (1-finger or full grip, no rotation)
          - 'WAVE_EMPTY'          : Empty-hand chaotic 3D waving + severe 0-15 Hz EMG artifact
          - 'OTHER_TOOL_HAMMER'   : Gripping tool + impulsive hammering (high acc_dyn, multi-axis)
        """
        u = _unit_vec(bolt_axis)
        n_packets = int(round(duration_s * 50.0))
        packets: List[SensorPacket] = []

        for p_idx in range(n_packets):
            t_pkt0 = self._t_s
            local_t0 = p_idx * 0.02

            emg1_samples: List[int] = []
            emg2_samples: List[int] = []
            for k in range(20):
                tk = t_pkt0 + k * 0.001
                lt = local_t0 + k * 0.001
                e1_amp, e2_amp, art = self._emg_profile(scenario, lt)
                v1 = self.emg_dc[0] + self._emg_burst(tk, e1_amp, art)
                v2 = self.emg_dc[1] + self._emg_burst(tk, e2_amp, art)
                emg1_samples.append(max(0, min(4095, int(round(v1)))))
                emg2_samples.append(max(0, min(4095, int(round(v2)))))

            slow_frames: List[Dict[str, Tuple[float, ...]]] = []
            for s_idx in range(2):
                ts = t_pkt0 + s_idx * 0.01
                lt = local_t0 + s_idx * 0.01
                fmg, tip, acc, gyro = self._slow_profile(scenario, lt, ts, u, extra_regrip_gap_s)
                slow_frames.append({"fmg": fmg, "tip": tip, "acc_g": acc, "gyro_dps": gyro})

            pkt = SensorPacket(
                seq=self._seq & 0xFFFF,
                t_ms=int(round(t_pkt0 * 1000.0)) & 0xFFFFFFFF,
                emg1=tuple(emg1_samples),
                emg2=tuple(emg2_samples),
                slow_frames=tuple(slow_frames),
            )
            packets.append(pkt)
            self._seq += 1
            self._t_s += 0.02

        return packets

    def _emg_profile(self, scenario: str, lt: float) -> Tuple[float, float, float]:
        """Return (flexor_amp, extensor_amp, motion_artifact_amp)."""
        if scenario in ("CALIB_REST", "IDLE"):
            return 8.0, 8.0, 0.0
        if scenario == "CALIB_GRIP":
            return 260.0, 220.0, 0.0
        if scenario == "WRENCH_RATCHET":
            mod = 0.75 + 0.25 * math.sin(2.0 * math.pi * 1.3 * lt)
            return 235.0 * mod, 195.0 * mod, 35.0
        if scenario == "WRENCH_SLOW_SPANNER":
            # 1.75 s cycle: 1.40 s heavy torque pull + 0.35 s spanner re-grip dip
            phase = lt % 1.75
            if phase < 1.40:
                return 255.0, 215.0, 25.0
            return 55.0, 45.0, 20.0
        if scenario == "WRENCH_THUMB_PUSH":
            # Lateral pinch + thumb push: strong wrist co-contraction even with N_tip == 1!
            mod = 0.80 + 0.20 * math.sin(2.0 * math.pi * 0.9 * lt)
            return 210.0 * mod, 185.0 * mod, 30.0
        if scenario == "GRIP_STILL":
            return 220.0, 175.0, 0.0
        if scenario == "WAVE_EMPTY":
            # Huge 6-11 Hz electrode motion artifact, near-zero true physiological EMG!
            return 18.0, 16.0, 320.0
        if scenario == "OTHER_TOOL_HAMMER":
            # Impulsive hammer strikes (~2.2 Hz) with asymmetric flexor burst
            pulse = max(0.0, math.sin(2.0 * math.pi * 2.2 * lt)) ** 4
            return 70.0 + 220.0 * pulse, 55.0 + 90.0 * pulse, 90.0
        raise ValueError(f"Unknown scenario: {scenario}")

    def _slow_profile(
        self,
        scenario: str,
        lt: float,
        ts: float,
        u: Tuple[float, float, float],
        extra_regrip_gap_s: float,
    ) -> Tuple[Tuple[float, ...], Tuple[float, ...], Tuple[float, ...], Tuple[float, ...]]:
        bx, by, bz = self.gyro_bias
        noise_g = lambda s=2.0: self.rng.gauss(0.0, s)
        noise_f = lambda s=8.0: self.rng.gauss(0.0, s)

        if scenario in ("CALIB_REST", "IDLE"):
            fmg = tuple(max(0.0, 22.0 + noise_f(4.0)) for _ in range(4))
            tip = tuple(max(0.0, 10.0 + noise_f(3.0)) for _ in range(4))
            acc = (0.02 + noise_g(0.01), -0.01 + noise_g(0.01), 1.00 + noise_g(0.01))
            gyro = (bx + noise_g(1.2), by + noise_g(1.2), bz + noise_g(1.2))
            return fmg, tip, acc, gyro

        if scenario == "CALIB_GRIP":
            fmg = tuple(max(0.0, 460.0 + noise_f(14.0)) for _ in range(4))
            tip = tuple(max(0.0, 520.0 + noise_f(14.0)) for _ in range(4))
            acc = (0.0 + noise_g(0.015), 0.0 + noise_g(0.015), 1.0 + noise_g(0.015))
            gyro = (bx + noise_g(1.5), by + noise_g(1.5), bz + noise_g(1.5))
            return fmg, tip, acc, gyro

        if scenario == "WRENCH_RATCHET":
            # Smooth 1.3 Hz oscillatory rotation tightly constrained to 3D axis u!
            w_mag = 125.0 * math.sin(2.0 * math.pi * 1.3 * lt)
            fmg = tuple(max(0.0, 340.0 + 35.0 * (i % 2) + noise_f(15.0)) for i in range(4))
            tip = (
                max(0.0, 440.0 + noise_f(18.0)),  # Thumb
                max(0.0, 420.0 + noise_f(18.0)),  # Index
                max(0.0, 360.0 + noise_f(18.0)),  # Middle
                max(0.0, 180.0 + noise_f(18.0)),  # Pinky
            )
            acc = (
                0.08 * math.cos(2.0 * math.pi * 1.3 * lt) + noise_g(0.02),
                0.06 * math.sin(2.0 * math.pi * 1.3 * lt) + noise_g(0.02),
                1.00 + noise_g(0.02),
            )
            gyro = (
                bx + w_mag * u[0] + noise_g(5.5),
                by + w_mag * u[1] + noise_g(5.5),
                bz + w_mag * u[2] + noise_g(5.5),
            )
            return fmg, tip, acc, gyro

        if scenario == "WRENCH_SLOW_SPANNER":
            # Slow heavy single-direction pull (1.40 s) + brief re-grip dip (0.35 s + optional extra gap)
            cycle = 1.75 + extra_regrip_gap_s
            phase = lt % cycle
            if phase < 1.40:
                w_mag = 78.0 * math.sin(math.pi * phase / 1.40)  # Unidirectional slow torque!
                fmg = tuple(max(0.0, 410.0 + noise_f(16.0)) for _ in range(4))
                tip = (
                    max(0.0, 480.0 + noise_f(18.0)),
                    max(0.0, 440.0 + noise_f(18.0)),
                    max(0.0, 380.0 + noise_f(18.0)),
                    max(0.0, 210.0 + noise_f(18.0)),
                )
            else:
                w_mag = -12.0  # Brief reposition pause
                fmg = tuple(max(0.0, 80.0 + noise_f(10.0)) for _ in range(4))
                tip = tuple(max(0.0, 30.0 + noise_f(8.0)) for _ in range(4))
            acc = (0.04 * math.sin(lt) + noise_g(0.02), 0.03 + noise_g(0.02), 1.0 + noise_g(0.02))
            gyro = (
                bx + w_mag * u[0] + noise_g(4.0),
                by + w_mag * u[1] + noise_g(4.0),
                bz + w_mag * u[2] + noise_g(4.0),
            )
            return fmg, tip, acc, gyro

        if scenario == "WRENCH_THUMB_PUSH":
            # ★ CRITICAL SCENARIO: Index middle-phalanx support + thumb-only push!
            # Only thumb fingertip FSR loads strongly (N_tip == 1, C_tip ~= 1.0);
            # forearm FMG & EMG co-contraction stay strong + 1-DOF axial rotation!
            w_mag = 95.0 * math.sin(2.0 * math.pi * 0.9 * lt)
            fmg = tuple(max(0.0, 315.0 + 25.0 * (i % 2) + noise_f(15.0)) for i in range(4))
            tip = (
                max(0.0, 470.0 + noise_f(18.0)),  # Thumb presses hard!
                max(0.0, 14.0 + noise_f(4.0)),    # Index TIP is NOT touching (middle phalanx supports wrench!)
                max(0.0, 12.0 + noise_f(4.0)),    # Middle tip open
                max(0.0, 10.0 + noise_f(4.0)),    # Pinky tip open
            )
            acc = (0.06 * math.cos(2.0 * math.pi * 0.9 * lt) + noise_g(0.02), 0.04 + noise_g(0.02), 1.0 + noise_g(0.02))
            gyro = (
                bx + w_mag * u[0] + noise_g(5.0),
                by + w_mag * u[1] + noise_g(5.0),
                bz + w_mag * u[2] + noise_g(5.0),
            )
            return fmg, tip, acc, gyro

        if scenario == "GRIP_STILL":
            # Static thumb press or firm static hold, practically zero rotation
            fmg = tuple(max(0.0, 360.0 + noise_f(15.0)) for _ in range(4))
            if int(lt) % 2 == 0:
                tip = (max(0.0, 480.0 + noise_f(15.0)), 15.0, 12.0, 10.0)  # 1-finger static press
            else:
                tip = tuple(max(0.0, 400.0 + noise_f(15.0)) for _ in range(4))  # static power hold
            acc = (0.0 + noise_g(0.015), 0.0 + noise_g(0.015), 1.0 + noise_g(0.015))
            gyro = (bx + noise_g(2.5), by + noise_g(2.5), bz + noise_g(2.5))
            return fmg, tip, acc, gyro

        if scenario == "WAVE_EMPTY":
            # Empty-hand chaotic 3D arm wave across all 3 axes (low R_uni, zero FSR/FMG)
            fmg = tuple(max(0.0, 35.0 + noise_f(8.0)) for _ in range(4))
            tip = tuple(max(0.0, 12.0 + noise_f(4.0)) for _ in range(4))
            acc = (
                0.55 * math.sin(2.0 * math.pi * 1.6 * lt) + noise_g(0.06),
                0.45 * math.cos(2.0 * math.pi * 1.1 * lt) + noise_g(0.06),
                1.0 + 0.35 * math.sin(2.0 * math.pi * 2.1 * lt),
            )
            gyro = (
                bx + 95.0 * math.sin(2.0 * math.pi * 1.4 * lt) + noise_g(8.0),
                by + 85.0 * math.cos(2.0 * math.pi * 1.9 * lt + 0.7) + noise_g(8.0),
                bz + 80.0 * math.sin(2.0 * math.pi * 0.8 * lt + 1.3) + noise_g(8.0),
            )
            return fmg, tip, acc, gyro

        if scenario == "OTHER_TOOL_HAMMER":
            # Gripping hammer handle + sharp high-g linear impact & multi-axis swing
            strike = math.sin(2.0 * math.pi * 2.2 * lt)
            impulse = 1.9 * (max(0.0, strike) ** 6)
            fmg = tuple(max(0.0, 350.0 + noise_f(18.0)) for _ in range(4))
            tip = (390.0, 370.0, 350.0, 260.0)
            acc = (
                0.45 * strike + impulse + noise_g(0.08),
                0.60 * math.cos(2.0 * math.pi * 2.2 * lt) + 0.8 * impulse,
                1.0 - 0.9 * impulse + noise_g(0.08),
            )
            # Multi-axis swing + high-frequency impact chatter
            gyro = (
                bx + 75.0 * math.sin(2.0 * math.pi * 2.2 * lt) + 30.0 * math.sin(2.0 * math.pi * 7.5 * lt),
                by + 65.0 * math.cos(2.0 * math.pi * 2.2 * lt + 0.5) + 25.0 * math.sin(2.0 * math.pi * 9.0 * lt),
                bz + 55.0 * math.sin(2.0 * math.pi * 4.4 * lt + 1.1),
            )
            return fmg, tip, acc, gyro

        raise ValueError(f"Unknown scenario: {scenario}")


# ── 단위 테스트용: 7가지 장면 × 3블록 합성 학습 데이터 (예전 step4 --sim 에서 옮김) ──

def build_synthetic_dataset(cfg, seed: int = 123) -> Tuple[np.ndarray, List[str], List[int], List[str]]:
    from ..engine.calibration import compute_calibration
    from ..engine.features import DualWindowExtractor
    bench = SyntheticBench(seed=seed)
    rest_pkts = bench.generate_scenario("CALIB_REST", 2.0)
    grip_pkts = bench.generate_scenario("CALIB_GRIP", 3.0)
    calib = compute_calibration(
        rest_emg1=[v for p in rest_pkts for v in p.emg1],
        rest_emg2=[v for p in rest_pkts for v in p.emg2],
        rest_fmg=[fr["fmg"] for p in rest_pkts for fr in p.slow_frames],
        rest_tip=[fr["tip"] for p in rest_pkts for fr in p.slow_frames],
        rest_gyro=[fr["gyro_dps"] for p in rest_pkts for fr in p.slow_frames],
        grip_emg1=[v for p in grip_pkts for v in p.emg1],
        grip_emg2=[v for p in grip_pkts for v in p.emg2],
        grip_fmg=[fr["fmg"] for p in grip_pkts for fr in p.slow_frames],
        grip_tip=[fr["tip"] for p in grip_pkts for fr in p.slow_frames],
    )

    plan = [
        ("IDLE", "IDLE", "idle_rest", (0, 0, 1)),
        ("WRENCH_RATCHET", "WRENCH", "wrench_power_ratchet", (0.7, 0.7, 0.1)),
        ("WRENCH_THUMB_PUSH", "WRENCH", "wrench_thumb_push", (0.2, 0.8, 0.5)),
        ("WRENCH_SLOW_SPANNER", "WRENCH", "wrench_slow_spanner", (0.6, 0.2, 0.7)),
        ("GRIP_STILL", "GRIP_STILL", "grip_static", (0, 0, 1)),
        ("WAVE_EMPTY", "WAVE_EMPTY", "wave_empty", (0, 0, 1)),
        ("OTHER_TOOL_HAMMER", "OTHER_TOOL", "other_tool_hammer", (0, 0, 1)),
    ]

    X, y, blocks, subs = [], [], [], []
    block_id = 0
    for repeat in range(3):  # 3 independent blocks per scenario -> true block-wise holdout!
        for scen, lbl, sub, axis in plan:
            block_id += 1
            ext = DualWindowExtractor(calib=calib, cfg=cfg)
            # Slightly vary bolt axis across repeats to test 3D invariance
            tilt = (axis[0] + 0.15 * repeat, axis[1] - 0.1 * repeat, axis[2] + 0.05 * repeat)
            for pkt in bench.generate_scenario(scen, duration_s=8.0, bolt_axis=tilt):
                ext.push_packet(pkt.emg1, pkt.emg2, pkt.slow_frames)
                if ext.ready and ext.packet_count % cfg.sampling.packets_per_infer == 0:
                    X.append(ext.extract_vector())
                    y.append(lbl)
                    blocks.append(block_id)
                    subs.append(sub)

    return np.asarray(X, dtype=np.float32), y, blocks, subs
