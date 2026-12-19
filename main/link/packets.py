"""Binary UDP protocol ('W1' 146B sensor packet & 'WR' 10B result packet).

100% wire-compatible with existing Pico sender/receiver firmware and wifi.py.
"""

from __future__ import annotations

import socket
import struct
import threading
import time
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from ..config import NetworkConfig

SENSOR_STRUCT = struct.Struct("<2sBBHI40H28H")
SENSOR_MAGIC = b"W1"

# ESP32 WROOM-32 암밴드 패킷 ('E2' 154B): EMG 2ch(20×2) + 2프레임×(FSR 4 + IMU1 6축 + IMU2 6축)
E2_STRUCT = struct.Struct("<2sBBHI40H32H")
E2_MAGIC = b"E2"

RESULT_STRUCT = struct.Struct("<2sBBBBI")
RESULT_MAGIC = b"WR"

STATE_IDLE = 0
STATE_WRENCH = 1
STATE_NAMES = {STATE_IDLE: "IDLE", STATE_WRENCH: "WRENCH (렌치돌리기)"}

# MPU-6050 scale factors (±4 g, ±500 deg/s — matches pico/wrench_sender.py)
ACCEL_LSB_PER_G = 8192.0
GYRO_LSB_PER_DPS = 65.5


@dataclass(frozen=True)
class SensorPacket:
    seq: int
    t_ms: int
    emg1: Tuple[int, ...]         # 20 raw 12-bit samples (1 kHz)
    emg2: Tuple[int, ...]         # 20 raw 12-bit samples (1 kHz)
    slow_frames: Tuple[Dict[str, Tuple[float, ...]], ...]  # 2 frames @ 100 Hz


def now_ms() -> int:
    return int(time.perf_counter() * 1000) & 0xFFFFFFFF


def _u16_to_s16(v: int) -> int:
    return v - 65536 if v > 32767 else v


def _s16_to_u16(v: int) -> int:
    clamped = max(-32768, min(32767, int(round(v))))
    return clamped & 0xFFFF


def parse_sensor_packet(data: bytes) -> SensorPacket:
    if len(data) == E2_STRUCT.size and data[:2] == E2_MAGIC:
        unpacked = E2_STRUCT.unpack(data)
        _magic, _ver, _dev, seq, t_ms = unpacked[:5]
        emg_raw = unpacked[5:45]
        emg1 = tuple(int(v) for v in emg_raw[0:40:2])
        emg2 = tuple(int(v) for v in emg_raw[1:40:2])
        slow_raw = unpacked[45:77]
        frames: List[Dict[str, Tuple[float, ...]]] = []
        for offset in (0, 16):
            s = slow_raw[offset : offset + 16]
            frames.append(
                {
                    "fmg": (float(s[0]), float(s[1]), float(s[2]), float(s[3])),
                    "tip": (0.0, 0.0, 0.0, 0.0),
                    "acc_g": (
                        _u16_to_s16(s[4]) / ACCEL_LSB_PER_G,
                        _u16_to_s16(s[5]) / ACCEL_LSB_PER_G,
                        _u16_to_s16(s[6]) / ACCEL_LSB_PER_G,
                    ),
                    "gyro_dps": (
                        _u16_to_s16(s[7]) / GYRO_LSB_PER_DPS,
                        _u16_to_s16(s[8]) / GYRO_LSB_PER_DPS,
                        _u16_to_s16(s[9]) / GYRO_LSB_PER_DPS,
                    ),
                    "imu2_acc_g": (
                        _u16_to_s16(s[10]) / ACCEL_LSB_PER_G,
                        _u16_to_s16(s[11]) / ACCEL_LSB_PER_G,
                        _u16_to_s16(s[12]) / ACCEL_LSB_PER_G,
                    ),
                    "imu2_gyro_dps": (
                        _u16_to_s16(s[13]) / GYRO_LSB_PER_DPS,
                        _u16_to_s16(s[14]) / GYRO_LSB_PER_DPS,
                        _u16_to_s16(s[15]) / GYRO_LSB_PER_DPS,
                    ),
                }
            )
        return SensorPacket(seq=seq, t_ms=t_ms, emg1=emg1, emg2=emg2, slow_frames=tuple(frames))

    if len(data) != SENSOR_STRUCT.size:
        raise ValueError(f"Expected {SENSOR_STRUCT.size} or {E2_STRUCT.size} bytes, got {len(data)}")
    unpacked = SENSOR_STRUCT.unpack(data)
    magic, _ver, _dev, seq, t_ms = unpacked[:5]
    if magic != SENSOR_MAGIC:
        raise ValueError(f"Invalid sensor packet magic: {magic!r}")

    emg_raw = unpacked[5:45]
    emg1 = tuple(int(v) for v in emg_raw[0:40:2])
    emg2 = tuple(int(v) for v in emg_raw[1:40:2])

    slow_raw = unpacked[45:73]
    frames: List[Dict[str, Tuple[float, ...]]] = []
    for offset in (0, 14):
        s = slow_raw[offset : offset + 14]
        frames.append(
            {
                "fmg": (float(s[0]), float(s[1]), float(s[2]), float(s[3])),
                "tip": (float(s[4]), float(s[5]), float(s[6]), float(s[7])),
                "acc_g": (
                    _u16_to_s16(s[8]) / ACCEL_LSB_PER_G,
                    _u16_to_s16(s[9]) / ACCEL_LSB_PER_G,
                    _u16_to_s16(s[10]) / ACCEL_LSB_PER_G,
                ),
                "gyro_dps": (
                    _u16_to_s16(s[11]) / GYRO_LSB_PER_DPS,
                    _u16_to_s16(s[12]) / GYRO_LSB_PER_DPS,
                    _u16_to_s16(s[13]) / GYRO_LSB_PER_DPS,
                ),
            }
        )
    return SensorPacket(seq=seq, t_ms=t_ms, emg1=emg1, emg2=emg2, slow_frames=tuple(frames))


def pack_sensor_packet(
    seq: int,
    t_ms: int,
    emg1: Sequence[int],
    emg2: Sequence[int],
    slow_frames: Sequence[Dict[str, Sequence[float]]],
    version: int = 1,
    device_id: int = 1,
) -> bytes:
    """Pack a 'W1' 146-byte sensor packet (useful for loopback tests & hardware simulators)."""
    if len(emg1) != 20 or len(emg2) != 20 or len(slow_frames) != 2:
        raise ValueError("Sensor packet requires 20 EMG samples/ch and 2 slow frames.")

    interleaved_emg: List[int] = []
    for a, b in zip(emg1, emg2):
        interleaved_emg.append(max(0, min(4095, int(round(a)))))
        interleaved_emg.append(max(0, min(4095, int(round(b)))))

    slow_u16: List[int] = []
    for fr in slow_frames:
        fmg = fr["fmg"]
        tip = fr["tip"]
        acc = fr["acc_g"]
        gyro = fr["gyro_dps"]
        for v in fmg:
            slow_u16.append(max(0, min(1023, int(round(v)))))
        for v in tip:
            slow_u16.append(max(0, min(1023, int(round(v)))))
        for v in acc:
            slow_u16.append(_s16_to_u16(v * ACCEL_LSB_PER_G))
        for v in gyro:
            slow_u16.append(_s16_to_u16(v * GYRO_LSB_PER_DPS))

    return SENSOR_STRUCT.pack(
        SENSOR_MAGIC,
        version & 0xFF,
        device_id & 0xFF,
        seq & 0xFFFF,
        t_ms & 0xFFFFFFFF,
        *interleaved_emg,
        *slow_u16,
    )


def pack_result_packet(state: int, prob_pct: int, ring: int = 0, flags: int = 0, t_ms: int | None = None) -> bytes:
    return RESULT_STRUCT.pack(
        RESULT_MAGIC,
        int(state) & 0xFF,
        max(0, min(100, int(prob_pct))),
        int(ring) & 0xFF,
        int(flags) & 0xFF,
        (now_ms() if t_ms is None else int(t_ms)) & 0xFFFFFFFF,
    )


def parse_result_packet(data: bytes) -> Tuple[int, int, int, int, int]:
    if len(data) != RESULT_STRUCT.size:
        raise ValueError(f"Expected {RESULT_STRUCT.size} bytes, got {len(data)}")
    magic, state, prob_pct, ring, flags, t_ms = RESULT_STRUCT.unpack(data)
    if magic != RESULT_MAGIC:
        raise ValueError(f"Invalid result magic: {magic!r}")
    return state, prob_pct, ring, flags, t_ms


def start_finder(net_cfg: NetworkConfig | None = None) -> threading.Thread:
    """Respond 'SH!' to Pico wifi.find_pc() 'SH?' broadcast on UDP 6002."""
    port = (net_cfg or NetworkConfig()).find_port

    def _loop() -> None:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("0.0.0.0", port))   # SO_REUSEADDR 없이: 다른 허브가 쓰면 실패 (Windows 포트 가로채기 방지)
        while True:
            try:
                data, addr = s.recvfrom(16)
                if data == b"SH?":
                    s.sendto(b"SH!", addr)
            except OSError:
                continue

    t = threading.Thread(target=_loop, daemon=True)
    t.start()
    return t
