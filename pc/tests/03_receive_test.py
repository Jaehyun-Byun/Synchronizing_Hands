# 노트북에서 실행: Pico가 Wi-Fi로 보낸 메시지를 받아서 화면에 출력한다.
import socket

PORT = 6000                      # 우편함 번호. Pico도 이 번호로 보낸다.
                                 # (5005는 Windows 미디어 공유 서비스가 이미 써서 피함)

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)   # UDP 받는 통로 만들기
sock.bind(("0.0.0.0", PORT))     # 이 노트북의 5005번 우편함을 연다
sock.settimeout(1.0)             # 1초마다 깨어나야 Ctrl+C로 끌 수 있다 (Windows)

print(f"기다리는 중... (포트 {PORT}, 끄려면 Ctrl+C)")
try:
    while True:
        try:
            data, addr = sock.recvfrom(1024)   # 편지가 올 때까지 기다림
        except TimeoutError:                   # 1초 동안 아무것도 안 옴
            continue
        print(f"{addr[0]} → {data.decode()}")  # 보낸 쪽 주소 → 내용
except KeyboardInterrupt:
    print("\n끝")
