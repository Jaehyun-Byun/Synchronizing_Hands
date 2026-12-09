# pico/ — Pico에서 도는 코드

노트북의 이 폴더가 **원본**이고, USB로 연결한 Pico에는 필요할 때 보내서 씁니다.
명령은 모두 프로젝트 폴더(`C:\Synchronizing_Hands\Synchronizing_Hands`)의 터미널에서 실행합니다.

```text
노트북 pico/ 폴더 (원본, GitHub)  ──USB──▶  Pico 보드
   lib/       ── cp (넣어 두기) ──▶     Pico 안에 계속 남음
   firmware/  ── run 또는 cp :main.py ▶ 실행 (main.py로 넣으면 전원만 넣어도 실행)
   checks/    ── run (한 번 실행) ──▶   실행만 하고 남지 않음
```

## 폴더

| 파일 | 하는 일 |
|---|---|
| **`firmware/`** | **실제로 쓰는 펌웨어** |
| `firmware/expert_sender.py` | 숙련자 Pico: 16채널(근전도 2, 근압력 4, 손끝 4, IMU) 수집, `W1` 1초 50번 전송 (UDP 6100) |
| `firmware/expert_sender_min.py` | 숙련자 Pico 최소 배선: 압력 1개(GP28 → 검지 칸) + IMU만. 나머지 칸은 0 |
| `firmware/assistant_receiver.py` | 보조자 Pico: 판단 `WR` 받기 (UDP 6101) → 원형 화면 + 보드 LED + GP15 LED |
| **`lib/`** | **Pico 안에 넣어 두는 부품** |
| `lib/config_example.py` | 설정 빈 양식 (GitHub에 올라감) |
| `lib/config.py` | 내 설정: Wi-Fi 목록, 노트북 주소 (**GitHub에 안 올라감**) |
| `lib/wifi.py` | `wifi.connect()` Wi-Fi 연결, `wifi.find_pc()` 노트북 자동 찾기 |
| `lib/pins.py` | 핀 배치 |
| `lib/gc9a01.py` | 원형 화면(GC9A01, 240x240) 부품 |
| `lib/icons.py` | 화면 그림 데이터. `tools/make_icons.py`가 만듦 (직접 고치지 않음) |
| **`checks/`** | **부품 하나씩 확인** |
| `checks/check_blink.py` | 보드 LED 깜빡이기 (Pico가 살아 있나) |
| `checks/check_wifi.py` | Wi-Fi 연결하고 Pico 주소 출력 |
| `checks/check_fsr.py` | 압력 센서 2개 값 보기 |
| `checks/check_display.py` | 원형 화면만 켜 보기 (다른 파일 필요 없음) |
| `checks/check_min_wiring.py` | 최소 배선(압력 1 + IMU) 점검, Wi-Fi 없이 USB로 |
| `checks/check_full_wiring.py` | 16채널 전체 배선 점검, Wi-Fi 없이 USB로 |

노트북 쪽(허브, 판단, 대시보드)은 [`hands/`](../hands/README.md)에 있습니다.

## 처음 한 번: 설정 만들고 Pico에 넣기

**1. 설정 파일 만들기** (이미 있으면 건너뛰기. 다시 하면 적은 내용이 지워짐)
```powershell
Copy-Item pico/lib/config_example.py pico/lib/config.py
```
`pico/lib/config.py`를 열어 Wi-Fi 이름(**2.4GHz**), 비밀번호를 채운다.

**2. 부품을 Pico에 넣기**

숙련자 Pico:
```powershell
uv run mpremote connect id:32B869F718D97AF9 cp pico/lib/config.py pico/lib/wifi.py pico/lib/pins.py :
```
보조자 Pico:
```powershell
uv run mpremote connect id:E6635C08CB332D2E cp pico/lib/config.py pico/lib/wifi.py pico/lib/pins.py pico/lib/gc9a01.py pico/lib/icons.py :
```
맨 끝의 `:`는 "Pico 안"이라는 뜻. `lib/`의 파일을 고치면 **이 명령을 다시** 실행해야 Pico에 반영된다.

## Pico 두 대 쓰기

명령 앞에 `connect id:고유번호`를 붙여 어느 Pico인지 고른다. 고유번호는 `uv run mpremote connect list`로 본다.

| Pico | 고유번호 | 보드 |
|---|---|---|
| 숙련자 (송신) | `32B869F718D97AF9` | Pico 2 W |
| 보조자 (수신) | `E6635C08CB332D2E` | Pico WH |

## 실행 순서

1. 노트북 허브
```powershell
uv run python -m hands.hub --source live --open
```
2. 보조자 Pico
```powershell
uv run mpremote connect id:E6635C08CB332D2E run pico/firmware/assistant_receiver.py
```
3. 숙련자 Pico (센서를 다 달았으면 `expert_sender.py`)
```powershell
uv run mpremote connect id:32B869F718D97AF9 run pico/firmware/expert_sender_min.py
```

노트북 주소는 적어 둘 필요 없다. Pico가 켜지면 노트북을 찾는다.

**임베드** (노트북 없이 전원만 넣으면 자동 실행): 펌웨어를 `main.py`라는 이름으로 넣는다.
```powershell
uv run mpremote connect id:32B869F718D97AF9 cp pico/firmware/expert_sender_min.py :main.py
```
```powershell
uv run mpremote connect id:E6635C08CB332D2E cp pico/firmware/assistant_receiver.py :main.py
```
되돌리려면 `uv run mpremote connect id:고유번호 rm :main.py`

## Pico 안 확인하기

| 하고 싶은 것 | 명령 |
|---|---|
| 연결된 Pico 찾기 (`2e8a`가 보이면 Pico) | `uv run mpremote connect list` |
| Pico 안 파일 목록 | `uv run mpremote ls` |
| Pico 안 파일 지우기 | `uv run mpremote rm 파일이름.py` |
| Pico와 한 줄씩 대화 (`>>>`) | `uv run mpremote repl` |
| 실행 멈추기 | `Ctrl + C` (`repl` 나가기는 `Ctrl + ]`) |

## 자주 막히는 것

| 증상 | 원인 → 해결 |
|---|---|
| `no device found` | Thonny가 Pico를 잡고 있음 → Thonny 닫기 |
| `connect list`에 Pico가 안 보임 | 충전 전용 케이블이거나 덜 꽂힘 → 케이블, 칸 바꾸기 |
| `no module named 'network'` | 일반 Pico용 펌웨어 → Pico W용 펌웨어 다시 깔기 |
| `노트북 찾는 중...`에서 멈춤 | 노트북 허브가 안 켜짐 → `uv run python -m hands.hub --source live` |
| `Wi-Fi 이름을 못 찾음 (-2)` | 5GHz Wi-Fi → 이름에 `5G`가 없는 2.4GHz Wi-Fi 쓰기 |
| `ImportError: no module named 'wifi'` | 부품을 Pico에 안 넣음 → 위의 "부품을 Pico에 넣기" |
| 설정을 고쳤는데 그대로 | Pico 안은 옛 파일 → `cp` 다시 하기 |
