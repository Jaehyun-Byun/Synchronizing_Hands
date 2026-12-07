# Feature_1/Wrench 공통 통신 규격 (PC 측)
# - 기존 pc/relay.py(포트 6000/6001)와 충돌하지 않도록 6100/6101 사용
# - Pico 자동 탐색(FIND_PORT=6002)은 Pico에 이미 들어 있는 wifi.py와 호환되도록 6002 유지
import socket
import struct
import threading
import time

FIND_PORT = 6002        # Pico wifi.find_pc() 호환 ("SH?" -> "SH!")
SENSOR_PORT = 6100      # 숙련자 Pico -> PC (16ch 센서 패킷 'W1', 50Hz)
RESULT_PORT = 6101      # PC -> 보조자 Pico (판정 결과 'WR', 10Hz)

# 센서 패킷 'W1' (총 146바이트 = uint16 73칸, 20ms마다 1패킷 = 50Hz):
#   헤더(10B): magic='W1'(2s), ver(B), dev(B), seq(H), t_ms(I)
#   EMG(80B):  20샘플 × 2ch = 40H (1,000Hz, 0~4095, 번갈아 emg1, emg2)
#   Slow(56B): 2프레임 × 14H = 28H (100Hz)
#              각 프레임 14칸: [fmg0, fmg1, fmg2, fmg3, tip_T, tip_I, tip_M, tip_P,
#                              ax, ay, az, gx, gy, gz]
SENSOR_STRUCT = struct.Struct("<2sBBHI40H28H")
SENSOR_MAGIC = b"W1"

# 결과 패킷 'WR' (총 10바이트, 10Hz):
#   magic='WR'(2s), state(B: 0=IDLE, 1=WRENCH), prob_pct(B: 0~100),
#   ring(B: 0=회색 대기, 1=파란/초록 활성), flags(B), t_ms(I)
RESULT_STRUCT = struct.Struct("<2sBBBBI")
RESULT_MAGIC = b"WR"

STATE_IDLE = 0
STATE_WRENCH = 1
STATE_NAMES = {STATE_IDLE: "IDLE", STATE_WRENCH: "WRENCH (렌치돌리기)"}

# MPU-6050 스케일 (pico/wrench_sender.py 설정과 동일: ±4g, ±500°/s)
ACCEL_LSB_PER_G = 8192.0
GYRO_LSB_PER_DPS = 65.5


def now_ms() -> int:
    return int(time.perf_counter() * 1000) & 0xFFFFFFFF


def _signed16(v: int) -> int:
    return v - 65536 if v > 32767 else v


def parse_sensor_packet(data: bytes):
    """'W1' 146바이트 패킷 파싱 -> (seq, t_ms, emg1[20], emg2[20], slow_frames[2]).
    slow_frames 각 원소는 dict: fmg(4), tip(4), acc_g(3), gyro_dps(3).
    """
    if len(data) != SENSOR_STRUCT.size:
        raise ValueError(f"bad size: {len(data)}")
    unpacked = SENSOR_STRUCT.unpack(data)
    magic, ver, dev, seq, t_ms = unpacked[:5]
    if magic != SENSOR_MAGIC:
        raise ValueError(f"bad magic: {magic!r}")

    emg_raw = unpacked[5:45]
    emg1 = emg_raw[0:40:2]      # 20샘플 (1kHz)
    emg2 = emg_raw[1:40:2]      # 20샘플 (1kHz)

    slow_raw = unpacked[45:73]  # 28 uint16 = 2프레임 × 14칸
    frames = []
    for offset in (0, 14):
        s = slow_raw[offset:offset + 14]
        fmg = (s[0], s[1], s[2], s[3])
        tip = (s[4], s[5], s[6], s[7])  # (엄지 T, 검지 I, 중지 M, 소지 P)
        acc_g = (
            _signed16(s[8]) / ACCEL_LSB_PER_G,
            _signed16(s[9]) / ACCEL_LSB_PER_G,
            _signed16(s[10]) / ACCEL_LSB_PER_G,
        )
        gyro_dps = (
            _signed16(s[11]) / GYRO_LSB_PER_DPS,
            _signed16(s[12]) / GYRO_LSB_PER_DPS,
            _signed16(s[13]) / GYRO_LSB_PER_DPS,
        )
        frames.append({
            "fmg": fmg,
            "tip": tip,
            "acc_g": acc_g,
            "gyro_dps": gyro_dps,
        })
    return seq, t_ms, emg1, emg2, frames


def pack_result_packet(state: int, prob_pct: int, ring: int = 0, flags: int = 0) -> bytes:
    return RESULT_STRUCT.pack(
        RESULT_MAGIC,
        int(state) & 0xFF,
        max(0, min(100, int(prob_pct))),
        int(ring) & 0xFF,
        int(flags) & 0xFF,
        now_ms(),
    )


def start_finder():
    """Pico가 'SH?'를 브로드캐스트하면 'SH!'로 응답해 노트북 IP를 알려준다."""
    def _loop():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("0.0.0.0", FIND_PORT))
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
