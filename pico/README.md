# pico/ — Pico W에서 도는 코드

노트북의 이 폴더가 **원본**이고, USB로 연결한 Pico에는 필요할 때 보내서 씁니다.
명령은 모두 프로젝트 폴더(`C:\Synchronizing_Hands\Synchronizing_Hands`)의 터미널에서 실행합니다.

```text
노트북 pico/ 폴더 (원본, GitHub)  ──USB──▶  Pico 보드
   lib/    ── cp (넣어 두기) ──▶   Pico 안에 계속 남음
   tests/  ── run (한 번 실행) ──▶ 실행만 하고 남지 않음
```

## 폴더

| 폴더 | 무엇 | Pico에는 |
|---|---|---|
| `lib/` | 다른 코드가 가져다 쓰는 **부품** (설정, Wi-Fi 연결) | `cp`로 **넣어 둔다** |
| `tests/` | 단계별로 **실행해 보는** 코드 | `run`으로 **실행만** 한다 |

| 파일 | 하는 일 |
|---|---|
| `lib/config_example.py` | 설정 빈 양식 (GitHub에 올라감) |
| `lib/config.py` | 내 설정: Wi-Fi 이름·비밀번호, 노트북 주소 (**GitHub에 안 올라감**) |
| `lib/wifi.py` | Wi-Fi 연결 부품. `wifi.connect()`로 연결, `wifi.find_pc()`로 노트북 주소 자동 찾기 |
| `lib/pins.py` | 핀 배치. 숙련자(근전도, MCP3008 ×2, IMU) + 보조자(원형 화면) |
| `lib/gc9a01.py` | 원형 화면(GC9A01, 240×240) 부품. 네모·삼각형 그리기 |
| `sender/main.py` | **숙련자 Pico (송신)**: 근전도 1kHz + 압력·IMU 100Hz 수집, 1초 50번 전송 → 노트북은 `pc/relay.py` (센서만 볼 땐 `pc/monitor.py`) |
| `receiver/main.py` | **보조자 Pico (수신)**: 노트북 판단(아이콘 번호)을 받아 원형 화면에 표시. 지금은 0 = 위 화살표, 1 = 아래 화살표 |
| `tests/01_blink.py` | 보드 LED 깜빡이기 |
| `tests/02_wifi_test.py` | Wi-Fi 연결하고 Pico 주소 출력 |
| `tests/03_send_test.py` | 노트북으로 "안녕 1~10" 보내기 → 노트북은 `pc/tests/03_receive_test.py` |
| `tests/04_stream_test.py` | 1초에 50번, 10초 보내기 → 노트북은 `pc/tests/04_receive_stream.py` |
| `tests/05_ping_test.py` | 보낸 뒤 메아리가 돌아오는 시간(왕복 지연) 재기 → 노트북은 `pc/tests/05_echo.py` |

번호가 같은 `pico/tests`와 `pc/tests` 파일은 **짝**입니다. 노트북 쪽을 먼저 켜고 Pico 쪽을 실행합니다.

## 처음 한 번: 설정 만들고 Pico에 넣기

**1. 설정 파일 만들기** (이미 있으면 건너뛰기. 다시 하면 적은 내용이 지워짐)
```powershell
Copy-Item pico/lib/config_example.py pico/lib/config.py
```
`pico/lib/config.py`를 열어 Wi-Fi 이름(**2.4GHz**), 비밀번호, 노트북 주소를 채운다.

**2. 부품을 Pico에 넣기**
```powershell
uv run mpremote cp pico/lib/config.py pico/lib/wifi.py pico/lib/pins.py :
```
맨 끝의 `:`는 "Pico 안"이라는 뜻. 코드가 `import config`, `import wifi`를 하면 **Pico 안에서** 찾기 때문에 넣어 둔다.

> `lib/`의 파일을 고치면 **이 명령을 다시** 실행해야 Pico에 반영된다.

## Pico 두 대 쓰기

명령 앞에 `connect id:고유번호`를 붙여 어느 Pico인지 고른다. 고유번호는 `uv run mpremote connect list`로 본다.

| Pico | 고유번호 | 보드 | 넣어 둘 부품 |
|---|---|---|---|
| 숙련자 (송신) | `32B869F718D97AF9` | Pico 2 W | `config.py` `wifi.py` `pins.py` |
| 보조자 (수신) | `E6635C08CB332D2E` | Pico WH | `config.py` `wifi.py` `pins.py` `gc9a01.py` `icons.py` |

**배선**

| 숙련자 Pico ← IMU | | 보조자 Pico ← 원형 화면 | |
|---|---|---|---|
| VCC | 3V3 (36번) | VCC | 3V3 (36번) |
| GND | GND (38번) | GND | GND (38번) |
| SDA | GP20 (26번) | SCL | GP10 (14번) |
| SCL | GP21 (27번) | SDA | GP11 (15번) |
| | | DC | GP8 (11번) |
| | | CS | GP9 (12번) |
| | | RST | GP12 (16번) |
| | | BL (있으면) | GP13 (17번) |

**전체 경로 돌려 보기** (터미널 3개, 이 순서로)
```powershell
uv run python pc/relay.py
```
```powershell
uv run mpremote connect id:E6635C08CB332D2E run pico/receiver/main.py
```
```powershell
uv run mpremote connect id:32B869F718D97AF9 run pico/sender/main.py
```
노트북 주소는 적어 둘 필요 없다. Pico가 켜지면 노트북을 찾는다 (노트북 주소는 공유기가 바꿀 수 있음).

**임베드** (노트북 없이 전원만 넣으면 자동 실행): Pico는 켜질 때 `main.py`를 실행한다.
```powershell
uv run mpremote connect id:32B869F718D97AF9 cp pico/sender/main.py :main.py
```
```powershell
uv run mpremote connect id:E6635C08CB332D2E cp pico/receiver/main.py :main.py
```
되돌리려면 `uv run mpremote connect id:고유번호 rm :main.py`

## Pico에서 실행하기

```powershell
uv run mpremote run pico/tests/01_blink.py
```
파일 이름만 바꿔서 쓴다. Pico에 저장하지 않고 한 번 실행하며, Pico가 출력하는 글자가 터미널에 보인다.

## Pico 안 확인하기

| 하고 싶은 것 | 명령 |
|---|---|
| 연결된 Pico 찾기 (`2e8a`가 보이면 Pico) | `uv run mpremote connect list` |
| Pico 안 파일 목록 | `uv run mpremote ls` |
| Pico 안 파일 내용 보기 | `uv run mpremote cat config.py` |
| Pico 안 파일 지우기 | `uv run mpremote rm 파일이름.py` |
| Pico와 한 줄씩 대화 (`>>>`) | `uv run mpremote repl` |

## 멈추기

| 상황 | 키 |
|---|---|
| 실행 중인 코드 멈추기 | `Ctrl + C` |
| `repl` 나가기 | `Ctrl + ]` |

## 자주 막히는 것

| 증상 | 원인 → 해결 |
|---|---|
| `no device found` | Thonny가 Pico를 잡고 있음 → Thonny 닫기 |
| `connect list`에 Pico가 안 보임 | 충전 전용 케이블이거나 덜 꽂힘 → 케이블·칸 바꾸기 |
| `no module named 'network'` | 일반 Pico용 펌웨어 → Pico W용 펌웨어 다시 깔기 |
| `노트북 찾는 중...`에서 멈춤 | 노트북에서 `pc/relay.py`(또는 `monitor.py`)가 안 켜짐 |
| `Wi-Fi 이름을 못 찾음 (-2)` | 5GHz Wi-Fi → 이름에 `5G`가 없는 2.4GHz Wi-Fi 쓰기 |
| `ImportError: no module named 'wifi'` | 부품을 Pico에 안 넣음 → 위의 "부품을 Pico에 넣기" |
| 설정을 고쳤는데 그대로 | Pico 안은 옛 파일 → `cp` 다시 하기 |
