# 노트북에서 실행: 받은 편지를 그대로 보낸 쪽에 바로 되돌려 보낸다 (메아리).
# Pico는 보낸 순간부터 메아리가 돌아올 때까지의 시간(왕복 지연)을 잰다.
import socket
import time

PORT = 6000

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", PORT))
sock.settimeout(0.5)

print(f"메아리 대기 중... (포트 {PORT}, 끄려면 Ctrl+C)")
count, tick = 0, time.time()
try:
    while True:
        try:
            data, addr = sock.recvfrom(1024)
            sock.sendto(data, addr)           # 받자마자 그대로 되돌려 보냄
            count += 1
        except TimeoutError:
            pass
        if time.time() - tick >= 1:           # 화면 출력은 1초에 한 번만 (출력도 시간이 걸림)
            if count:
                print(f"  1초 동안 {count}개 되돌려 보냄")
            count, tick = 0, time.time()
except KeyboardInterrupt:
    print("\n끝")
