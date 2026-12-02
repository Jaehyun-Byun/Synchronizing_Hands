# Wi-Fi 연결 부품. 다른 코드에서 `import wifi` 후 `wifi.connect()` 한 줄로 쓴다.
import network
import time

import config


def connect(timeout_s=10):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    wlan.config(pm=0xa11140)      # 절전 모드 끄기: 켜져 있으면 전송이 늦어지고 잘 빠진다
    if not wlan.isconnected():
        wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)
        deadline = time.ticks_add(time.ticks_ms(), timeout_s * 1000)
        while not wlan.isconnected():
            if time.ticks_diff(deadline, time.ticks_ms()) < 0:
                raise RuntimeError("Wi-Fi 연결 실패. tests/02_wifi_test.py로 먼저 확인하세요.")
            time.sleep(0.2)
    print("Wi-Fi 연결됨. Pico 주소:", wlan.ifconfig()[0])
    return wlan
