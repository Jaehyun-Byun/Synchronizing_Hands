# Synchronizing Hands

ESP32 멀티모달 전완 암밴드(EMG 2, FSR 4, IMU 1) 기반 실시간 동작 인식 및 협업 웨어러블 프로젝트입니다.

## 프로젝트 구조

```text
Synchronizing_Hands/
├── firmware/          <- [1] ESP32 암밴드 펌웨어 (Arduino C++)
│   ├── armband_sender/     실전 메인 펌웨어 (센서 측정 및 Wi-Fi/USB 전송)
│   └── diagnostics/        하드웨어 단독 점검용 (배선 확인, IMU 단독, 원형 LCD)
│
├── app/               <- [2] PC 메인 프로그램 (Python + Web)
│   ├── config.py           모든 설정 숫자 모음
│   ├── usb_bridge.py       Wi-Fi 안 될 때 USB 시리얼 -> UDP 중계기
│   ├── link/               ESP32 패킷 수신 및 녹화/재생
│   ├── engine/             신호 필터, 5초 보정, 특징 추출, AI 판단 (Random Forest)
│   ├── hub/                실시간 서버 본체
│   ├── dashboard/          브라우저 웹 화면
│   ├── sim/                하드웨어 없이 시험하는 가상 시뮬레이터
│   └── data/               실행 중 쌓이는 보정값, 녹화, 학습된 모델
│
├── desktop_launcher/  <- [3] 원클릭 GUI 실행기 및 .exe 빌드
├── tests/             <- [4] 자동화 테스트 (30개)
├── hardware/          <- [5] 3D 프린팅 파일 (3d_models/) 및 퍼프보드 배선도 (perfboard/)
├── research/          <- [6] 논문 로드맵, PDF (papers/), 데이터셋 (datasets/)
└── _legacy/           <- [7] 안 쓰는 구버전 보관함
```

## 환경 세팅

### 1. 저장소 클론 및 Python 환경 설치

Python 3.12 이상과 [`uv`](https://docs.astral.sh/uv/)가 필요합니다.

```powershell
git clone https://github.com/Jaehyun-Byun/Synchronizing_Hands.git
cd Synchronizing_Hands
uv sync
```

### 2. 실행

```powershell
# 원클릭 GUI 런처 (권장)
uv run python desktop_launcher/launcher.py

# PC 허브 + 웹 대시보드 (실제 ESP32 연결)
uv run python -m app.hub --source live --open

# PC 허브 + 웹 대시보드 (하드웨어 없이 가상 시뮬레이터)
uv run python -m app.hub --source sim --open

# 자동화 테스트 확인
uv run python -m unittest discover -s tests -t .
```

### 3. ESP32 펌웨어 세팅

1. `desktop_launcher/launcher.py` GUI에서 2.4GHz Wi-Fi 정보 입력 후 바로 업로드하거나,
2. Arduino IDE에서 `esp32` (by Espressif Systems) 보드 패키지를 설치한 뒤 `firmware/armband_sender/armband_sender.ino`를 업로드합니다.
3. Wi-Fi 비밀번호 파일(`firmware/armband_sender/wifi_config.h`)은 Git에 올리지 않습니다.
