# Pico에서 실행: 1초에 50번씩 10초 동안 번호(0, 1, 2, ...)를 노트북에 보낸다.
# 노트북은 번호가 빠졌는지 보고 손실률을 계산한다.
import socket
import time

import config
import wifi                       # Pico 안에 저장해 둔 Wi-Fi 연결 부품 (pico/lib/wifi.py)

PORT = 6000
RATE = 50                         # 1초에 몇 번 (실제 센서 전송과 같은 속도)
SECONDS = 10
INTERVAL_MS = 1000 // RATE        # 20ms마다 한 번

wifi.connect()
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
total = RATE * SECONDS
errors = 0

print(f"{SECONDS}초 동안 {total}개 보내는 중...")
start = time.ticks_ms()
for seq in range(total):
    try:
        sock.sendto(str(seq).encode(), (config.PC_IP, PORT))
    except OSError:               # Pico 쪽에서 보내기 자체가 실패한 경우
        errors += 1
    # 다음 보낼 시각까지 기다린다 (시작 시각 기준이라 오차가 쌓이지 않음)
    wait = time.ticks_diff(time.ticks_add(start, (seq + 1) * INTERVAL_MS), time.ticks_ms())
    if wait > 0:
        time.sleep_ms(wait)

took = time.ticks_diff(time.ticks_ms(), start) / 1000
print(f"끝: {total}개 시도, Pico에서 실패 {errors}개, {took:.1f}초 걸림")
