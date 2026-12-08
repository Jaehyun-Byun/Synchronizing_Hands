# Hands_WRENCH — 기능 1 렌치 돌리기 인식

숙련자 장갑·슬리브(손끝 FSR 4 · 팔뚝 FMG 4 · EMG 2 · 손등 IMU)를 숙련자 Pico 가 50 Hz 로 보내면,
PC 의 **허브**가 0.1초마다 "지금 렌치를 돌리나"를 판단해 보조자 Pico 원형 화면(GC9A01)에 렌치 아이콘을 켠다.
보정 · 녹화 · 학습 · 조정 · 결과 확인은 전부 **웹 작업대**에서 한다.

```text
숙련자 Pico ──W1 50 Hz (UDP 6100)──▶ 허브 (PC) ──WR 10 Hz (UDP 6101)──▶ 보조자 Pico 원형 화면
                                       │
                                       └─▶ 웹 작업대 http://127.0.0.1:8765  (보기 · 버튼)
                                           대시보드 http://127.0.0.1:8765/dashboard/  (같은 허브 · 같은 데이터)
```

## 바로 해 보기 (하드웨어 없이)

프로젝트 루트(`C:\Synchronizing_Hands\Synchronizing_Hands`)에서:

```powershell
uv run python -m Hands_WRENCH.hub --open
```

1. 오른쪽 **시뮬** 탭 → **시뮬 한 번에 준비** (시뮬 사람으로 보정 → 10분 분량 학습 녹화 → 학습)
2. 동작 버튼(렌치 / 헷갈리는 동작 / 일상)을 눌러 보며 왼쪽에서 확인
   - 보조자 화면 미리보기 (실제 Pico 그림과 같은 모양), 렌치 확률, 물리 문턱 결과
   - 센서 신호 8초 (마우스를 올리면 그 순간 값), 판단 근거 표, 실시간 채점(감지 · 지연 · 오탐)
3. **설정** 탭에서 문턱을 바꾸면 바로 적용된다 (`data/active.json` 에 저장)

## 실제 장비로

처음 한 번: 두 Pico 모두에 Wi-Fi 부품(`config.py` · `wifi.py`)을 넣는다 → [`pico/README.md`](../pico/README.md) "처음 한 번".
Pico 를 두 대 꽂았으면 아래 `mpremote` 명령 앞에 `connect id:고유번호` 를 붙인다 (같은 문서 "Pico 두 대 쓰기").

| 순서 | 웹 작업대 | 터미널 (같은 일) |
|---|---|---|
| 0. 배선 점검 | – | `uv run mpremote run Hands_WRENCH/pico/step0_hardware_check.py` |
| 숙련자 Pico 켜기 | – | `uv run mpremote run Hands_WRENCH/pico/wrench_sender.py` |
| 보조자 Pico 켜기 | **보조자 Pico** 탭에서 연결 확인 | `uv run mpremote run Hands_WRENCH/pico/wrench_receiver.py` |
| 허브 켜기 | `uv run python -m Hands_WRENCH.hub --source live --open` | |
| 1. 보정 | **보정** 탭 | `uv run python -m Hands_WRENCH.steps.step1_calibrate --name 이름` |
| 2. 문턱 확인 | 왼쪽 **판단 근거** 표 | `uv run python -m Hands_WRENCH.steps.step2_inspect_physics` |
| 3. 학습용 녹화 | **녹화** 탭 (숫자 키 1~9, 0 = 멈춤) | `uv run python -m Hands_WRENCH.steps.step3_collect_dataset --name 이름` |
| 4. 학습·검증 | **학습** 탭 | `uv run python -m Hands_WRENCH.steps.step4_train_eval` |
| 5. 실시간 | 허브가 켜져 있으면 이미 동작 | `uv run python -m Hands_WRENCH.steps.step5_run_realtime` |

- 웹과 단계 스크립트는 같은 `hub/core.py` 함수를 쓴다 → 결과·파일이 같다. 다만 **동시에 둘을 켜면** UDP 6100 을 서로 쓰려 해서 하나가 실패한다.
- 녹화 키(`config.RECORD_LABELS`): 1 쉬기 · 2 렌치(손 전체 왕복) · 3 렌치(엄지 밀기) · 4 렌치(한 방향+다시 잡기) · 5 육각렌치 · 6 쥐고 가만히·누르기 · 7 빈손 흔들기 · 8 다른 공구 · 9 헷갈리는 비틀기(뚜껑·판 옮기기)
- 동작마다 20~30초씩 2~3번 끊어서 녹화한다. 키를 누른 뒤 1.5초와 블록 끝 0.5초는 학습에서 자동으로 뺀다.
- 보조자 화면: 아이콘 켜짐(청록 테두리 + 렌치) · 꺼짐(회색 테두리) · **연결 끊김(회색 X)** — 허브가 센서 끊김을 알리거나, 1.5초 넘게 결과가 안 오면.

## 대시보드 (`/dashboard/`)

`dashboard/web` 화면("Synchronizing Hands · 대시보드")도 **이 허브가 같이 띄운다**. 허브 하나가 UDP 6002·6100·6101 과 웹을 모두 맡으므로
작업대와 대시보드가 같은 보정 · 녹화 · 모델 · 판단을 본다. `dashboard/` 폴더 파일은 고치지 않았다 (연결부: `hub/dashboard_view.py`).

- **`dashboard/hub.py` 는 같이 켜지 않는다.** UDP 포트를 서로 쓰려 해서 나중에 켠 쪽이 "사용 중"으로 실패한다. 켜져 있으면 그 창을 닫고 이 허브를 켠다.
- Pico 없이 화면만 볼 때: `--no-udp` (UDP 를 열지 않음).
- 데이터는 `Hands_WRENCH/data/` 하나다. `dashboard/hub.py` 가 쓰던 `dataset.csv` · `raw_session.jsonl` · `calib.json` 은 쓰지 않는다.

| 대시보드 버튼 | 이 허브에서 하는 일 |
|---|---|
| 가상 피코 신호 · 동작 고르기 | 시뮬 입력, 고른 동작 반복 (끄면 실기기 입력) |
| 5초 개인 보정 | 보정 탭과 같음 → `data/calib/calib_<월일_시분>.json`, 바로 사용 |
| 녹화 버튼 · 일시정지(0) | `data/sessions/<시각>_대시보드.jsonl` (일시정지 30초 넘으면 파일을 닫음) |
| 실제 수집 데이터로 학습 | 사람이 녹화한 파일 전부로 학습. 바로 쓰지 않음 → 목록에서 "실시간에 연결". 이름 끝 `real` = 실기기 녹화, `sim` = 가상 신호 녹화 |
| 합성 벤치마크로 검증 학습 | 새 시뮬 사람으로 학습 녹화를 만들어 학습 (지금 보정·모델은 그대로) |
| 수집 데이터 초기화 | 지우지 않고 `data/sessions/지운_녹화/<시각>/` 으로 옮김 (되돌리려면 다시 `sessions/` 로) |
| 필터 · 문턱 · 안정화 스위치 | 진단용, 저장 안 함 (끈 동안 작업대 위에 알림) |
| 보조자 테스트 아이콘 | 보조자 화면에 2초 동안 렌치 아이콘 |

대시보드가 읽는 상태 모양이 `dashboard/hub.py` 와 맞는지는 `tests/test_07_dashboard_contract.py` 가 확인한다.

## 판단 순서 (0.1초마다)

```text
패킷 → EMG 필터(20~450 Hz, 60 Hz 노치) → 두 창 특징 ─┬─ 짧은 창 0.25 s : 쥐었나 (손끝 · 팔뚝 · 근전도)
                                                      └─ 긴 창 1.5 s   : 돌렸나 (각도 · 한 축 · 세기 · 반경 · 왕복)
     → 물리 문턱 (렌치일 수 없으면 확률 0) → Random Forest 렌치 확률 → 안정화 (0.65 이상 5번 연속 켜기, 0.35 미만 5번 끄기)
```

프리셋(`engine/presets.py`, 웹 **설정** 탭에서 바꿈):

| | v2 (예전) | v3 (기본) |
|---|---|---|
| 회전 특징 | 가속도 변화(중력 섞임) | 중력 뺀 가속 · **회전 반경**(볼트 축까지 거리) · 쥔 채로 돈 각 |
| 물리 문턱 | 쥐었나 + 돌렸나 | + 쥔 채로 25° 이상 · 1.5초 안에 방향 전환 1번 이상 · 반경을 잴 수 있을 때(일치도 0.30 이상) 4.5 cm 미만이면 거절 (드라이버·뚜껑 같은 제자리 비틀기) |
| 켜기 | 0.3초 연속 | 0.5초 연속 |
| Wi-Fi 손실 | 그냥 이어 붙임 | 0.2초 이하 직선으로 메움, 더 길면 창을 비우고 다시 채움 |
| 학습 라벨 | 그대로 | 키 누른 뒤 1.5초 · 블록 끝 0.5초 제외 |

## 시뮬레이터로 검증

```powershell
uv run python -m Hands_WRENCH.sim.check                 # 8명 × (같은 날 · 다른 날 · 나쁜 날) × 5분, figma_v1 / v2 / v3 비교
uv run python -m Hands_WRENCH.sim.tune                  # 문턱 격자 탐색 (검증과 다른 사람들로)
uv run python -m unittest discover -s Hands_WRENCH/tests -t .
```

결과는 `data/reports/sim_check_<시각>.md` (웹 **파일** 탭에서도 보기). 시뮬레이터는 사람마다 손 크기·힘·센서 위치·잡음,
재착용(보정 후 센서 밀림), Wi-Fi 손실·지연, 학습 키를 늦게 누르는 버릇까지 흉내 낸다.

최근 결과 (2026-12-08, IMU 저역 필터 켬, [`sim_check_20261208_0924.md`](data/reports/sim_check_20261208_0924.md)):

| 조건 | 시스템 | 렌치 감지 | 보조자 화면까지(중앙) | 오탐 / 10분 |
|---|---|---|---|---|
| 같은 날 | figma_v1 · v2 · **v3** | 100% · 100% · **96%** | 0.17 · 0.50 · **1.44 s** | 86.6 · 28.6 · **4.0** |
| 다른 날 (재착용) | figma_v1 · v2 · **v3** | 100% · 97% · **92%** | 0.23 · 0.58 · **1.47 s** | 81.1 · 26.3 · **2.7** |
| 나쁜 날 (Wi-Fi · 슬리브 밀림) | figma_v1 · v2 · **v3** | 100% · 99% · **92%** | 0.30 · 0.70 · **1.60 s** | 68.7 · 23.8 · **3.6** |

- v3 가 놓치는 것: 대부분 **빡빡한 볼트**(작은 각으로 천천히) — 같은 날 7/10, 다른 날 9/14, 나쁜 날 1/6. 육각렌치는 전부 감지.
- v3 오탐: 페트병 뚜껑 · 판 들어 옮기기가 대부분 → 녹화 키 9(헷갈리는 비틀기)로 실제 데이터를 넣어 주면 줄어든다.
- 오탐을 줄인 대신 늦게 켜진다 (보조자 화면까지 중앙 1.4초). 더 빨리 켜야 하면 **설정** 탭 "켜기 · 연속"을 줄인다
  (tune 결과: 5 → 3번이면 0.2초 빨라지고 오탐 4 → 7회/10분).

## 폴더

```text
Hands_WRENCH/
├── config.py          모든 상수 (창 · 필터 · 문턱 · 안정화 · 포트 · 녹화 키 · 특징 이름)
├── engine/            판단 엔진 (네트워크·하드웨어와 무관)
│   ├── filters.py       EMG 필터          ├── grip.py      쥐었나 특징 (0.25 s)
│   ├── motion.py        돌렸나 특징 (1.5 s, v3 회전 반경)
│   ├── features.py      두 창 추출기 + 패킷 끊김 처리
│   ├── gate.py          물리 문턱         ├── stabilizer.py  확률 → 화면 상태 (깜빡임 막기)
│   ├── model.py         Random Forest 학습·검증·저장
│   ├── recognizer.py    실시간 판단기 (위를 한 줄로)
│   ├── calibration.py   개인 보정         ├── dataset.py   녹화 → 학습 데이터
│   └── presets.py       v2 / v3
├── link/              W1 · WR 패킷, 녹화(JSONL)·재생, UDP
├── hub/               허브: core.py (보정·녹화·학습·판단·보조자 전송) · sources.py (시뮬 · 실기기 · 재생) · server.py (웹 API)
│                      dashboard_view.py = 대시보드(/dashboard/) 연결부
├── web/               웹 작업대 (index.html · style.css · app.js, 외부 라이브러리 없음)
├── steps/             터미널용 1~5단계 (허브 함수를 그대로 씀)
├── sim/               현실 시뮬레이터 (world · actions · scenarios) + 채점·비교 (scoring · check · tune)
│                      figma_v1_features.py = 예전 Feature_1/Wrench 특징 코드 사본 (비교 기준, 원본은 _archive)
├── pico/              숙련자 송신 · 보조자 수신 · 배선 점검 펌웨어
├── tests/             단위·통합 테스트
└── data/              (git 에 안 올림, 리포트 .md 만 올림)
    ├── calib/<이름>.json         보정
    ├── sessions/<시각>_<이름>.jsonl  원시 패킷 녹화 (첫 줄 머리말: 보정 · 프리셋)
    ├── models/<이름>.pkl + .json  모델 + 검증 리포트
    ├── reports/                  시뮬 검증 결과
    └── active.json               지금 쓰는 프리셋 · 보정 · 모델 · 조정값
```

## 하드웨어 확인할 것

- **손끝 4개가 어느 손가락인가**: 코드·Figma 는 엄지·검지·중지·**새끼**(약지 제외). 약지를 쓰면 시뮬은 `--fingers TIMR` 로 확인할 수 있다.
- **MCP3008 채널 순서**: 코드(`pico/wrench_sender.py` `SINGLE_MCP3008`)는 CH0~3 = 팔뚝 FMG, CH4~7 = 손끝인데 Figma 핀 배치는 반대(CH0~3 = 손가락). 실제 배선에 맞춰 하나로 통일한다.
- **IMU 내부 저역 필터**: 송신 펌웨어가 MPU-6050 DLPF(~44 Hz)를 켠다(망치 충격이 100 Hz 샘플에 접혀 들어오는 것 방지). 시뮬레이터 기본값도 같다(`sim/world.py` `FIRMWARE_DLPF`).
