# esp32/ — ESP32 WROOM-32 암밴드 펌웨어 (EMG 2 + FSR 4 + IMU 2)

기존 Pico 버전은 `_archive/pico_20261213/`로 보관했고, 이제 **일반 ESP32 (WROOM-32 DevKit 30핀/38핀)**에서 **Arduino C++**로 실행합니다.  
ESP32 내장 **ADC1 6채널**을 그대로 쓰므로 **MCP3008이 필요 없습니다.**

## 핀 배치 (WROOM-32 · Wi-Fi 충돌 없는 ADC1 + I2C0)

| 센서 | 위치 (암밴드) | ESP32 핀 | 비고 |
|---|---|---|---|
| **EMG1** (굽힘근) | 0° 손바닥 | **GPIO 36 (VP)** | ADC1_CH0 · 1 kHz |
| **EMG2** (폄근) | 180° 손등 | **GPIO 39 (VN)** | ADC1_CH3 · 1 kHz |
| **FSR1** (●) | 45° | **GPIO 32 (D32)** | ADC1_CH4 · 100 Hz (`3V3─FSR─핀─10kΩ─GND`) |
| **FSR2** (●●) | 135° | **GPIO 33 (D33)** | ADC1_CH5 · 100 Hz |
| **FSR3** (●●●) | 225° | **GPIO 34 (D34)** | ADC1_CH6 · 100 Hz |
| **FSR4** (●●●●) | 315° | **GPIO 35 (D35)** | ADC1_CH7 · 100 Hz |
| **IMU1** (MPU-6050) | 90° 엄지쪽 (암밴드) | **SDA=GPIO 25 (D25), SCL=GPIO 26 (D26)** | **`AD0 → GND`** (I2C 주소 `0x68`) |
| **IMU2** (MPU-6050) | 보조 IMU (선택) | **SDA=GPIO 25 (D25), SCL=GPIO 26 (D26)** | **`AD0 → 3.3V`** (I2C 주소 `0x69`) |

> **주의**: ESP32는 Wi-Fi를 켜면 ADC2 핀(`GPIO 0,2,4,12~15,25~27`)을 읽을 수 없습니다. 반드시 위 ADC1 핀(`32~39`)만 사용하세요.

## Arduino IDE 업로드 순서

1. **Arduino IDE** → `보드 매니저`에서 **`esp32` (by Espressif Systems)** 설치 → 보드 **`ESP32 Dev Module`** 선택 (추가 외부 라이브러리 불필요)
2. **배선 점검 (Wi-Fi 불필요)**: `esp32/check_wiring/check_wiring.ino` 열기 → 업로드 → 시리얼 모니터(`115200 baud`)에서 8개 모듈 수치 확인
3. **실시간 웹 연동**:
   - `esp32/armband_sender/wifi_config.h`에서 Wi-Fi 이름·비번 확인
   - `esp32/armband_sender/armband_sender.ino` 업로드
   - 노트북에서 허브 실행:
     ```powershell
     uv run python -m main.hub --source live --open
     ```
   - 브라우저 **`http://127.0.0.1:8765/`**에서 **EMG 2 + FSR 4 + IMU 2 (8채널)** 실시간 시각화 확인!
