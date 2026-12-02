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
| `lib/wifi.py` | Wi-Fi 연결 부품. `wifi.connect()` 한 줄로 연결 |
| `tests/01_blink.py` | 보드 LED 깜빡이기 |
| `tests/02_wifi_test.py` | Wi-Fi 연결하고 Pico 주소 출력 |
| `tests/03_send_test.py` | 노트북으로 "안녕 1~10" 보내기 → 노트북은 `pc/tests/03_receive_test.py` |
| `tests/04_stream_test.py` | 1초에 50번, 10초 보내기 → 노트북은 `pc/tests/04_receive_stream.py` |

번호가 같은 `pico/tests`와 `pc/tests` 파일은 **짝**입니다. 노트북 쪽을 먼저 켜고 Pico 쪽을 실행합니다.

## 처음 한 번: 설정 만들고 Pico에 넣기

**1. 설정 파일 만들기** (이미 있으면 건너뛰기. 다시 하면 적은 내용이 지워짐)
```powershell
Copy-Item pico/lib/config_example.py pico/lib/config.py
```
`pico/lib/config.py`를 열어 Wi-Fi 이름(**2.4GHz**), 비밀번호, 노트북 주소를 채운다.

**2. 부품을 Pico에 넣기**
```powershell
uv run mpremote cp pico/lib/config.py pico/lib/wifi.py :
```
맨 끝의 `:`는 "Pico 안"이라는 뜻. 코드가 `import config`, `import wifi`를 하면 **Pico 안에서** 찾기 때문에 넣어 둔다.

> `lib/`의 파일을 고치면 **이 명령을 다시** 실행해야 Pico에 반영된다.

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
| `Wi-Fi 이름을 못 찾음 (-2)` | 5GHz Wi-Fi → 이름에 `5G`가 없는 2.4GHz Wi-Fi 쓰기 |
| `ImportError: no module named 'wifi'` | 부품을 Pico에 안 넣음 → 위의 "부품을 Pico에 넣기" |
| 설정을 고쳤는데 그대로 | Pico 안은 옛 파일 → `cp` 다시 하기 |
