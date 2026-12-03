# 보조자 Pico 펌웨어 (수신): 노트북 판단을 받아 보여 준다
#
# 노트북(pc/relay.py)이 보낸 판단 결과(아이콘 번호)를 받아 보여 준다.
#   - 켜지면 노트북에 "HELLO"를 보내 자기 주소를 알린다 (1초 동안 아무것도 안 오면 다시 알림)
#   - 결과를 받으면 바로 그대로 돌려보낸다 → 노트북이 왕복 시간을 잰다
#   - 아이콘이 바뀔 때만 화면을 바꾼다 (지금은 화면이 없어 글자 출력 + 보드 LED 깜빡)
#
# 결과 패킷 (10바이트): 'SR', 아이콘(0~8), 확신도(0~255), 센서 순번, 노트북 시각(ms)
#
# 실행: uv run mpremote connect id:<보조자 Pico> run pico/receiver/main.py   (먼저 lib/의 config, wifi를 넣어 둔다)
import socket

from machine import Pin

import wifi

PORT = 6001

led = Pin("LED", Pin.OUT)


def show(icon, conf):
    """아이콘 하나를 보여 준다. 원형 화면(GC9A01)이 오면 여기만 바꾼다."""
    print("아이콘", icon, "| 확신도", conf)
    led.toggle()


wlan = wifi.connect()
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", PORT))
sock.settimeout(1)
pc = (wifi.find_pc(wlan), PORT)
sock.sendto(b"HELLO", pc)
print("노트북 판단 기다리는 중... (Ctrl+C로 멈춤)")

current = -1
try:
    while True:
        try:
            data, addr = sock.recvfrom(64)
        except OSError:                 # 1초 동안 안 옴 → 노트북에 다시 알림
            sock.sendto(b"HELLO", pc)
            continue
        if len(data) != 10 or data[:2] != b"SR":
            continue
        sock.sendto(data, addr)         # 메아리 먼저 (왕복 시간 측정용)
        if data[2] != current:
            current = data[2]
            show(current, data[3])
except KeyboardInterrupt:
    pass
finally:
    led.off()
    sock.close()
    print("끝")
