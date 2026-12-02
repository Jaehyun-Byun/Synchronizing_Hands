# Pico W를 Wi-Fi에 연결하고 받은 주소를 출력한다. 연결되면 LED가 켜진다.
import network
import time
from machine import Pin

import config                     # Pico 안에 저장된 config.py (Wi-Fi 이름, 비밀번호)

led = Pin("LED", Pin.OUT)
wlan = network.WLAN(network.STA_IF)   # STA = 공유기에 붙는 쪽
wlan.active(True)
wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)

print("연결 중", end="")
for _ in range(20):               # 최대 10초 기다림
    if wlan.isconnected():
        break
    print(".", end="")
    time.sleep(0.5)
print()

if wlan.isconnected():
    led.on()
    print("연결됨! Pico 주소:", wlan.ifconfig()[0])
else:
    reason = {
        network.STAT_NO_AP_FOUND: "Wi-Fi 이름을 못 찾음 (이름 오타, 또는 5GHz 전용)",
        network.STAT_WRONG_PASSWORD: "비밀번호 틀림",
    }.get(wlan.status(), "연결 실패")
    print("실패:", reason, "| 상태 코드", wlan.status())
