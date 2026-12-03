# 노트북에서 실행: 숙련자 Pico(송신) → 노트북 판단 → 보조자 Pico(수신).
#   1. 숙련자 Pico(pico/sender/main.py)의 센서 패킷을 받는다 (포트 6000, 1초 50개)
#   2. 0.1초마다 판단한다. 지금은 시험용 규칙:
#        엄지 끝 FSR을 누름(엄지·검지 OK 사인) → OK 손 그림
#        안 누름 → IMU로 숙련자 Pico 정방향 → 위 화살표, 뒤집힘 → 아래 화살표
#      (센서가 다 오면 judge()를 머신러닝 판단으로 바꾼다)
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

UP, DOWN, OK, BLANK = 0, 1, 2, 3       # 아이콘 번호 (pico/receiver/main.py와 같아야 함). BLANK = 빈 화면
NAMES = {UP: "위", DOWN: "아래", OK: "OK", BLANK: "빈 화면", None: "빈 화면"}
AXIS = 2                                # IMU 가속도 축 0=x 1=y 2=z. 보드를 눕혀 두고 뒤집으면 z
ONE_G = 8192                            # 가속도 ±4g 설정에서 1g = 8192
FLIP_G = 0.5                            # +0.5g보다 크면 위, -0.5g보다 작으면 아래. 그 사이면 그대로
PRESS_ON = 300                          # 엄지 FSR(0~1023)이 이보다 크면 "누름"
PRESS_OFF = 150                         # 누른 뒤엔 이보다 작아져야 "뗌" (경계에서 깜빡이지 않게)


def now_ms():
    return int(time.perf_counter() * 1000) & 0xFFFFFFFF


def parse(data):
    magic, ver, dev, seq, t_ms, *v = PACKET.unpack(data)
    if magic != b"SH":
        raise ValueError("not ours")
    return seq, v[0:40:2], v[1:40:2], v[40:80]


def signed(v):
    return v - 65536 if v > 32767 else v


def gravity(window):
    """가장 최근 패킷의 IMU 가속도(AXIS 축), g 단위. 패킷 하나에 IMU 2번 → 평균"""
    s = window[-1][2]
    return (signed(s[14 + AXIS]) + signed(s[34 + AXIS])) / 2 / ONE_G


def thumb(window):
    """가장 최근 패킷의 엄지 FSR 값 (0~1023). 패킷 하나에 2번 → 큰 쪽"""
    s = window[-1][2]
    return max(s[8], s[28])


last_icon = None
pressed = False


def judge(window):
    """최근 센서 패킷들 → (아이콘, 확신도 0~255).
    지금은 시험용 규칙: 엄지 FSR을 누르면 OK, 아니면 IMU로 위/아래."""
    global last_icon, pressed
    f = thumb(window)
    pressed = f > (PRESS_OFF if pressed else PRESS_ON)
    if pressed:
        return OK, min(255, f // 4)
    g = gravity(window)
    if g > FLIP_G:
        last_icon = UP
    elif g < -FLIP_G:
        last_icon = DOWN
    if last_icon is None:               # IMU가 없으면 뗐을 때 빈 화면
        return BLANK, 0
    return last_icon, min(255, int(abs(g) * 255))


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
                    if icon is not None:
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
            if window:
                now = OK if pressed else last_icon
                line += f" | 엄지 {thumb(window):4d} | IMU {gravity(window):+.2f}g → {NAMES[now]}"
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
