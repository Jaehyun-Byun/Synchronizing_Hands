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


FIND_PORT = 6002


def find_pc(wlan):
    """노트북 주소 찾기. 노트북 주소는 공유기가 바꿀 수 있어서 적어 두지 않는다.
    같은 Wi-Fi 전체에 "SH?"를 외치면 노트북(pc/relay.py, pc/monitor.py)이 "SH!"로 대답한다.
    노트북 프로그램이 켜질 때까지 계속 외친다."""
    import socket
    ip, mask = wlan.ifconfig()[:2]
    bcast = ".".join(str(int(a) | (255 - int(m))) for a, m in zip(ip.split("."), mask.split(".")))
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if hasattr(socket, "SO_BROADCAST"):
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(0.5)
    print("노트북 찾는 중... (노트북에서 pc/relay.py 또는 pc/monitor.py를 켜 두세요)")
    try:
        while True:
            s.sendto(b"SH?", (bcast, FIND_PORT))
            try:
                data, addr = s.recvfrom(16)
            except OSError:
                continue
            if data == b"SH!":
                print("노트북 찾음:", addr[0])
                return addr[0]
    finally:
        s.close()
