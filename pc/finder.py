# Pico가 노트북 주소를 찾을 수 있게 대답해 주는 부품 (pico/lib/wifi.py의 find_pc와 짝).
# Pico가 같은 Wi-Fi 전체에 "SH?"를 외치면 "SH!"로 대답한다 → Pico는 대답이 온 주소를 노트북으로 쓴다.
# 사용: import finder; finder.start()
import socket
import threading

FIND_PORT = 6002


def _answer():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("0.0.0.0", FIND_PORT))
    while True:
        data, addr = s.recvfrom(16)
        if data == b"SH?":
            s.sendto(b"SH!", addr)


def start():
    threading.Thread(target=_answer, daemon=True).start()
