# Pico에서 실행: Wi-Fi에 연결한 뒤 노트북에 "안녕 1", "안녕 2"... 를 1초마다 보낸다.
import network
import socket
import time

import config                     # Wi-Fi 이름, 비밀번호, 노트북 주소(PC_IP)

PORT = 6000                       # 노트북의 우편함 번호 (pc/tests/03_receive_test.py와 같아야 함)

# 1. Wi-Fi 연결 (02_wifi_test.py와 같은 내용)
wlan = network.WLAN(network.STA_IF)
wlan.active(True)
wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)
for _ in range(20):
    if wlan.isconnected():
        break
    time.sleep(0.5)
if not wlan.isconnected():
    raise SystemExit("Wi-Fi 연결 실패. 02_wifi_test.py로 먼저 확인하세요.")
print("Pico 주소:", wlan.ifconfig()[0], "→ 노트북", config.PC_IP)

# 2. 보내기
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)   # UDP 보내는 통로
for i in range(1, 11):
    msg = "안녕 " + str(i)
    sock.sendto(msg.encode(), (config.PC_IP, PORT))       # 노트북 주소:6000 으로 보냄
    print("보냄:", msg)
    time.sleep(1)
print("끝")
