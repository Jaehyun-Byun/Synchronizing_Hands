# Wi-Fi 연결 부품 (다중 Wi-Fi 자동 스캔·우선순위 접속 + 노트북 자동 탐색)
import network
import time

import config

FIND_PORT = 6002


def _candidates():
    """config.WIFI_LIST + 단일 WIFI_SSID 를 중복 없이 순서대로 반환."""
    out = []
    seen = set()
    for item in getattr(config, "WIFI_LIST", ()) or ():
        if isinstance(item, (tuple, list)) and len(item) >= 2 and item[0] and item[0] not in seen:
            out.append((str(item[0]), str(item[1])))
            seen.add(str(item[0]))
    ssid = getattr(config, "WIFI_SSID", "")
    pwd = getattr(config, "WIFI_PASSWORD", "")
    if ssid and ssid not in seen:
        out.append((str(ssid), str(pwd)))
    return out


def connect(timeout_s=10):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    wlan.config(pm=0xA11140)      # 절전 모드 끄기: 전송 지연·손실 방지
    if wlan.isconnected():
        print("Wi-Fi 이미 연결됨. Pico 주소:", wlan.ifconfig()[0])
        return wlan

    cands = _candidates()
    if not cands:
        raise RuntimeError("config.py 에 Wi-Fi 정보가 없습니다.")

    # 주변 2.4 GHz AP 를 먼저 스캔해 실제로 잡히는 SSID 부터 우선 시도 (없는 공유기 대기 시간 절약)
    visible = set()
    try:
        for ap in wlan.scan():
            name = ap[0].decode("utf-8", "ignore") if isinstance(ap[0], (bytes, bytearray)) else str(ap[0])
            if name:
                visible.add(name)
    except Exception:
        pass

    ordered = [c for c in cands if c[0] in visible] + [c for c in cands if c[0] not in visible]
    if visible:
        matched = [c[0] for c in cands if c[0] in visible]
        print("Wi-Fi 스캔 완료 | 목록 일치:", matched if matched else "없음(순서대로 시도)")

    for ssid, pwd in ordered:
        print("Wi-Fi 연결 시도:", ssid)
        try:
            wlan.disconnect()
        except Exception:
            pass
        wlan.connect(ssid, pwd)
        deadline = time.ticks_add(time.ticks_ms(), timeout_s * 1000)
        while not wlan.isconnected():
            if time.ticks_diff(deadline, time.ticks_ms()) < 0:
                break
            time.sleep(0.2)
        if wlan.isconnected():
            print("Wi-Fi 연결됨:", ssid, "| Pico 주소:", wlan.ifconfig()[0])
            return wlan
        print("  → 실패:", ssid)

    raise RuntimeError("등록된 Wi-Fi 연결 실패. config.py 의 WIFI_LIST 와 2.4GHz 여부를 확인하세요.")


def find_pc(wlan):
    """노트북 주소 찾기 (서브넷 브로드캐스트 + config.PC_IP 직접 탐색 동시 사용)."""
    import socket

    ip, mask = wlan.ifconfig()[:2]
    bcast = ".".join(str(int(a) | (255 - int(m))) for a, m in zip(ip.split("."), mask.split(".")))
    fallback_ip = getattr(config, "PC_IP", "")
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if hasattr(socket, "SO_BROADCAST"):
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(0.5)
    print("노트북 찾는 중... (UDP 6002 브로드캐스트 + 직접 탐색)")
    try:
        while True:
            try:
                s.sendto(b"SH?", (bcast, FIND_PORT))
            except OSError:
                pass
            if fallback_ip:
                try:
                    s.sendto(b"SH?", (fallback_ip, FIND_PORT))
                except OSError:
                    pass
            try:
                data, addr = s.recvfrom(16)
            except OSError:
                continue
            if data == b"SH!":
                print("노트북 찾음:", addr[0])
                return addr[0]
    finally:
        s.close()
