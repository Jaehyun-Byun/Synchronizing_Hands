# Pico에서 실행: 노트북에 번호를 보내고, 메아리가 돌아올 때까지 걸린 시간(왕복 지연)을 잰다.
# 노트북은 pc/tests/05_echo.py를 먼저 켜 둔다.
import socket
import time

import config
import wifi

PORT = 6000
COUNT = 200                       # 200번 잰다
GAP_MS = 50                       # 0.05초마다 한 번 (10초 걸림)
WAIT_MS = 300                     # 0.3초 안에 안 돌아오면 "잃어버림"으로 친다

wifi.connect()
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.settimeout(WAIT_MS / 1000)

times = []                        # 왕복 시간(ms)을 모아 둠
lost = 0
print(f"{COUNT}번 재는 중... (약 {COUNT * GAP_MS // 1000}초)")
for seq in range(COUNT):
    start = time.ticks_us()                           # 보내기 직전 시각 (마이크로초)
    sock.sendto(str(seq).encode(), (config.PC_IP, PORT))
    try:
        while True:                                   # 내 번호가 돌아올 때까지 받기
            data = sock.recv(64)
            if data == str(seq).encode():
                break
        rtt = time.ticks_diff(time.ticks_us(), start) / 1000
        times.append(rtt)
    except OSError:                                   # 0.3초 동안 안 돌아옴
        lost += 1
    time.sleep_ms(GAP_MS)

times.sort()
n = len(times)
if n:
    print("--- 왕복 지연 (Pico → 노트북 → Pico) ---")
    print(f"가장 빠름 {times[0]:.1f}ms | 보통(중간값) {times[n // 2]:.1f}ms | "
          f"평균 {sum(times) / n:.1f}ms")
    print(f"느린 5% 기준 {times[int(n * 0.95)]:.1f}ms | 가장 느림 {times[-1]:.1f}ms")
    print(f"한쪽 방향은 대략 왕복의 절반: 약 {times[n // 2] / 2:.1f}ms")
print(f"잃어버림 {lost}/{COUNT}번")
