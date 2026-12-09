# 이 파일을 같은 폴더에 config.py로 복사해서 채운다. config.py는 GitHub에 올라가지 않는다.
WIFI_LIST = [
    ("와이파이 이름 1", "비밀번호 1"),
    # ("핫스팟 이름", "비밀번호"),
]
WIFI_SSID = WIFI_LIST[0][0]
WIFI_PASSWORD = WIFI_LIST[0][1]
PC_IP = "192.168.0.39"   # 브로드캐스트 차단 공유기용 보조 주소 (평소엔 wifi.find_pc 자동 탐색)
