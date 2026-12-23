# firmware/ — ESP32 암밴드 펌웨어 모음

**WEMOS LoLin32 Lite (ESP32 WROOM-32)** 보드에서 실행되는 Arduino C++ 코드입니다.
**실제 사용하는 메인 펌웨어**와 **배선/부품 단독 점검용 스케치**를 분리해 두었습니다.

---

## 폴더 구성

```text
firmware/
├── armband_sender/               ★ 메인 펌웨어 (실시간 센서 측정 + Wi-Fi/USB 전송)
│   ├── armband_sender.ino
│   └── wifi_config.h             (Wi-Fi 이름/비밀번호 — Git 제외)
└── diagnostics/                  🔧 하드웨어 디버깅·부품 단독 점검용
    ├── check_wiring/             EMG 2 + FSR 4 + IMU 1 배선 수치 시리얼 출력
    ├── test_imu_only/            MPU-6050 I2C 연결 단독 점검
    └── lcd_gc9a01_test/          보조자 원형 LCD (GC9A01) 화면 단독 테스트
```

---

## 핀 배치 (LoLin32 Lite · ADC1 + I2C0)

| 센서 | ESP32 핀 | 샘플링 | 비고 |
| :--- | :--- | :---: | :--- |
| **EMG1** (굽힘근) | `GPIO 39 (VN)` | 1 kHz | ADC1_CH3 · 12-bit |
| **EMG2** (폄근) | `GPIO 36 (VP)` | 1 kHz | ADC1_CH0 · 12-bit |
| **FSR1 ~ FSR4** (팔뚝 압력) | `GPIO 33, 32, 35, 34` | 100 Hz | ADC1 · `3.3V ─ FSR ─ 핀 ─ 10kΩ ─ GND` |
| **IMU1** (MPU-6050) | `SDA=GPIO 19`, `SCL=GPIO 23` | 100 Hz | `AD0 → GND` (`0x68`) · ±4g, ±500 dps |
| **내장 LED** | `GPIO 22` | - | LOW=켜짐 (스트리밍 중 점등) |

> **주의**: ESP32는 Wi-Fi를 켜면 ADC2 핀을 읽을 수 없으므로 반드시 위 ADC1 핀(`32~39`)만 사용합니다.

---

## 업로드 방법

1. **가장 쉬운 방법**: `uv run python desktop_launcher/launcher.py` 실행 → GUI에서 Wi-Fi 입력 후 원클릭 업로드
2. **Arduino IDE 직접 업로드**:
   * 보드 매니저에서 `esp32` (by Espressif Systems) 설치 → 보드 `ESP32 Dev Module` 선택
   * 배선 점검 시 `firmware/diagnostics/check_wiring/check_wiring.ino` 업로드 (시리얼 `115200 baud`)
   * 실시간 실행 시 `firmware/armband_sender/armband_sender.ino` 업로드 후 PC에서 `uv run python -m app.hub --source live --open`
