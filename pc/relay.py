# 노트북에서 실행: 숙련자 Pico(송신) → 노트북 판단 → 보조자 Pico(수신).
#   1. 숙련자 Pico(pico/sender/main.py)의 센서 패킷을 받는다 (포트 6000, 1초 50개)
#   2. 0.1초마다 "지금 어떤 손동작인가"를 판단한다 (지금은 임시 판단 → 나중에 머신러닝으로 교체)
#   3. 결과(아이콘 번호)를 보조자 Pico(pico/receiver/main.py)로 보낸다 (포트 6001)
#   4. 보조자 Pico가 바로 돌려보내는 메아리로 노트북 ↔ 보조자 Pico 왕복 시간을 잰다
#
# 주소는 어디에도 적어 두지 않는다: 두 Pico가 켜지면 노트북을 찾고(finder), 보조자 Pico는 "HELLO"로 자기를 알린다.
#
# 실행: uv run python pc/relay.py
import select
import socket
import statistics
import struct
import time
from collections import deque

import finder

SENSOR_PORT = 6000
RESULT_PORT = 6001
JUDGE_EVERY = 5                         # 센서 패킷 5개(0.1초)마다 판단 1번
PACKET = struct.Struct("<2sBBHI80H")    # pico/sender/main.py 패킷과 같아야 함
RESULT = struct.Struct("<2sBBHI")       # 'SR', 아이콘, 확신도(0~255), 센서 순번, 노트북 시각(ms)


def now_ms():
    return int(time.perf_counter() * 1000) & 0xFFFFFFFF


def parse(data):
    magic, ver, dev, seq, t_ms, *v = PACKET.unpack(data)
    if magic != b"SH":
        raise ValueError("not ours")
    return seq, v[0:40:2], v[1:40:2], v[40:80]


def judge(window):
    """최근 센서 패킷들 → (아이콘 0~8, 확신도 0~255).
    임시: 2초마다 아이콘을 하나씩 넘긴다. 센서가 오면 여기를 머신러닝 판단으로 바꾼다."""
    return int(time.time() // 2) % 9, 255


finder.start()
sens = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sens.bind(("0.0.0.0", SENSOR_PORT))
res = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
res.bind(("0.0.0.0", RESULT_PORT))
print(f"기다리는 중... 센서 {SENSOR_PORT}, 보조자 Pico {RESULT_PORT} (끄려면 Ctrl+C)")

receiver = None
window = deque(maxlen=10)               # 최근 0.2초치
last_seq, lost, got, sent, acked = None, 0, 0, 0, 0
rtts = []
tick = time.time()
try:
    while True:
        ready, _, _ = select.select([sens, res], [], [], 0.2)

        if sens in ready:
            data, _ = sens.recvfrom(2048)
            try:
                seq, emg1, emg2, slow = parse(data)
            except (ValueError, struct.error):
                seq = None
            if seq is not None:
                if last_seq is not None and 0 < (seq - last_seq) % 65536 - 1 < 1000:
                    lost += (seq - last_seq) % 65536 - 1
                last_seq = seq
                got += 1
                window.append((emg1, emg2, slow))
                if receiver and got % JUDGE_EVERY == 0:
                    icon, conf = judge(window)
                    res.sendto(RESULT.pack(b"SR", icon, conf, seq, now_ms()), receiver)
                    sent += 1

        if res in ready:
            data, addr = res.recvfrom(64)
            if data == b"HELLO":
                if receiver != addr:
                    print(f"보조자 Pico 찾음: {addr[0]}")
                receiver = addr
            elif len(data) == RESULT.size and data[:2] == b"SR":
                rtts.append((now_ms() - RESULT.unpack(data)[4]) & 0xFFFFFFFF)
                acked += 1

        if time.time() - tick >= 1:
            tick = time.time()
            line = f"센서 {got}개 받음(손실 {lost}) | 판단 보냄 {sent} / 메아리 {acked}"
            if rtts:
                r = sorted(rtts)
                line += (f" | 보조자 Pico 왕복 중앙 {statistics.median(r):.0f}ms "
                         f"95% {r[int(len(r) * 0.95) - 1]}ms 최대 {r[-1]}ms")
            elif not receiver:
                line += " | 보조자 Pico 아직 없음"
            print(line)
            rtts = []
except KeyboardInterrupt:
    print("\n끝")
