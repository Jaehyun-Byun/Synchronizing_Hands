# 노트북에서 실행: 송신 Pico(pico/sender/main.py)가 보낸 패킷을 받아 1초마다 상태를 보여 준다.
#   - 패킷이 1초에 50개 오나, 빠진 게 있나
#   - Pico 안의 시계로 0.02초마다 정확히 만들어졌나 (수집 타이밍)
#   - 각 센서 값의 크기 (센서가 오면 신호 확인용으로 그대로 씀)
#
# 실행: uv run python pc/monitor.py
import socket
import struct
import time

import finder

PORT = 6000
PACKET = struct.Struct("<2sBBHI80H")   # pico/sender/main.py의 패킷 모양과 같아야 함
HAND = ("엄지", "검지", "중지", "약지", "소지", "손바닥")


def parse(data):
    magic, ver, dev, seq, t_ms, *v = PACKET.unpack(data)
    if magic != b"SH":
        raise ValueError("not ours")
    slow = [v[40 + 20 * k: 60 + 20 * k] for k in (0, 1)]
    imu = [[x - 65536 if x > 32767 else x for x in s[14:20]] for s in slow]   # IMU는 부호 있는 값
    return seq, t_ms, v[0:40:2] + v[1:40:2], slow, imu


def mean(xs):
    return sum(xs) / len(xs) if xs else 0


finder.start()
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", PORT))
sock.settimeout(0.5)
print(f"송신 Pico 기다리는 중... (포트 {PORT}, 끄려면 Ctrl+C)")

got, last_seq, lost_total, recv_total = [], None, 0, 0
tick = time.time()
try:
    while True:
        try:
            data, _ = sock.recvfrom(2048)
            seq, t_ms, emg, slow, imu = parse(data)
            if last_seq is not None:
                gap = (seq - last_seq) % 65536 - 1
                if 0 < gap < 1000:
                    lost_total += gap
            last_seq = seq
            recv_total += 1
            got.append((t_ms, emg, slow, imu))
        except TimeoutError:
            pass
        except (ValueError, struct.error):
            continue

        if time.time() - tick < 1:
            continue
        tick = time.time()
        if not got:
            continue
        n = len(got)
        span = (got[-1][0] - got[0][0]) / (n - 1) if n > 1 else 0
        e1 = [x for g in got for x in g[1][:20]]
        e2 = [x for g in got for x in g[1][20:]]
        sd = lambda xs: (sum((x - mean(xs)) ** 2 for x in xs) / len(xs)) ** 0.5
        band = [round(mean([g[2][k][c] for g in got for k in (0, 1)])) for c in range(8)]
        hand = [round(mean([g[2][k][8 + c] for g in got for k in (0, 1)])) for c in range(6)]
        imu = [round(mean([g[3][k][c] for g in got for k in (0, 1)])) for c in range(6)]
        loss = lost_total / (lost_total + recv_total)
        print(f"{n}개/초 | 패킷 간격(Pico 시계) {span:.1f}ms | 누적 손실 {loss:.1%} | "
              f"근전도 평균 {mean(e1):.0f}/{mean(e2):.0f} 흔들림 {sd(e1):.0f}/{sd(e2):.0f}")
        print(f"   밴드 {band} | 손 " + " ".join(f"{h}={v}" for h, v in zip(HAND, hand)) + f" | IMU {imu}")
        got = []
except KeyboardInterrupt:
    print("\n끝")
