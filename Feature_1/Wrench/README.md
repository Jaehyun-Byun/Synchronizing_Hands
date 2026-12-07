# Feature 1 · 렌치돌리기 (Wrench Turning) 단계별 실습 가이드

기존 `pico/`, `pc/`, `pico_modulue_test/` 코드와 **완전히 분리된 독립 실습 폴더**입니다.
**Step 0(배선 확인) → Step 1(5초 보정) → Step 2(수식 체감) → Step 3(데이터 수집) → Step 4(Random Forest 학습) → Step 5(원형 화면 실시간 완성)** 순으로 하나씩 실행하면, 피그마 `01 · 렌치돌리기` 설계가 그대로 동작합니다.

---

## 0. 16채널 배선 확인표 (숙련자 Pico 2 W)

기본 설정은 **MCP3008 1개(`SINGLE_MCP3008 = True`)**입니다. MCP3008 2개를 쓰실 경우 `pico/step0_sensor_check.py`와 `pico/wrench_sender.py` 상단의 `SINGLE_MCP3008 = False`로만 바꾸세요.

| 센서 | 채널 수 | 핀 연결 (Pico 2 W) | 비고 |
|---|---|---|---|
| 팔뚝 EMG 2ch | 2 | `GP26` (굽힘근), `GP27` (폄근) | Pico 내장 ADC, **1,000 Hz** |
| 팔뚝 FMG 4ch | 4 | MCP3008 `CH0~CH3` (`CS=GP17`, `SCK=18`, `MOSI=19`, `MISO=16`) | 90° 간격, **100 Hz** |
| 손끝 FSR 4ch | 4 | **1개 모드**: MCP3008 `CH4=엄지(T), CH5=검지(I), CH6=중지(M), CH7=소지(P)`<br>**2개 모드**: MCP3008 #2(`CS=GP22`) `CH0=T, CH1=I, CH2=M, CH4=P` | 약지 제외 4손가락, **100 Hz** |
| 손목 IMU 6축 | 6 | `I2C0`: `SDA=GP20`, `SCL=GP21`, 주소 `0x68` (MPU-6050) | `±4g`, `±500°/s`, **100 Hz** |

*(보조자 Pico WH의 GC9A01 원형 화면은 기존 배선 `GP8~GP13`을 그대로 사용합니다.)*

---

## 1. 단계별 실습 순서 (프로젝트 루트 `C:\Synchronizing_Hands\Synchronizing_Hands`에서 실행)

### [Step 0] 16채널 배선 점검 (USB 시리얼, Wi-Fi 불필요)
```powershell
uv run mpremote connect id:32B869F718D97AF9 run Feature_1/Wrench/pico/step0_sensor_check.py
```
- **통과 기준**:
  - `IMU 연결됨 ✓` 출력 확인
  - 엄지(`T`)·검지(`I`)·중지(`M`)·소지(`P`)를 하나씩 눌렀을 때 해당 칸 숫자와 막대(`####`)가 독립적으로 반응
  - 주먹을 쥐면 `EMGpp`와 `FMG[0..3]`가 상승, 손목을 돌리면 `GYRO`가 `±100~300 dps`로 반응

---

### [Step 1] 16채널 Wi-Fi 전송 + 5초 개인 캘리브레이션 (`data/calib.json`)
- **터미널 1 (숙련자 Pico 송신 시작 — Step 1~5 내내 켜 둠)**:
```powershell
uv run mpremote connect id:32B869F718D97AF9 run Feature_1/Wrench/pico/wrench_sender.py
```
- **터미널 2 (노트북 5초 보정 & 정규화 모니터)**:
```powershell
uv run python Feature_1/Wrench/pc/step1_live_monitor.py
```
- 안내에 따라 **2초 힘 빼기(= 0.0)** → **3초 꽉 쥐기(= 1.0)** 진행 → `Feature_1/Wrench/data/calib.json` 자동 저장.
- **통과 기준**: 힘을 빼면 `EMG/FMG/TIP`가 `0.00~0.08`, 꽉 쥐면 `0.80~1.05` 근처로 정규화되어 출력됨.

---

### [Step 2] 0.2초·1.0초 이중 윈도우 수식 실시간 체험 (학습 전 규칙 미리보기)
```powershell
uv run python Feature_1/Wrench/pc/step2_feature_viewer.py
```
- 실제로 4가지 동작을 번갈아 해 보며 터미널 숫자가 피그마 수식 `(1)~(3)`대로 움직이는지 확인:
  1. **가만히 쉬기**: `N_tip=0, E_rot=0.00, ZC_w=0` → `IDLE`
  2. **렌치 쥐고 안 돌리기**: `N_tip>=2, F_grip↑, E_rot=0.00` → `정적 파지`
  3. **빈손으로 손목 흔들기**: `N_tip=0, E_rot↑, ZC_w>=2` → `빈손 흔듦`
  4. **실제 렌치 돌리기**: `N_tip>=2, F_grip↑, E_rot>=0.40, ZC_w>=2, Theta↑` → `★ WRENCH`

---

### [Step 3] 4가지 상황 학습 데이터 수집 (`data/dataset.csv`)
```powershell
uv run python Feature_1/Wrench/pc/step3_collect_data.py
```
- 숫자키를 눌러 **각 동작을 30~60초(300~600샘플)**씩 수집합니다.
  - **`1`**: `IDLE` (휴식)
  - **`2`**: `WRENCH` (렌치돌리기 — 빠른/느린 속도, 다양한 각도 섞기!)
  - **`3`**: `GRIP_STILL` (렌치·나사 쥐거나 누르고 버티기)
  - **`4`**: `WAVE_EMPTY` (빈손으로 팔·손목 흔들기)
  - **`0` / `Space`**: 일시정지 *(자세 바꾸는 동안 꼭 멈추고, 각 클래스당 2~3번 끊어 찍으면 검증이 더 정확합니다!)*
  - **`q`**: 저장 후 종료

---

### [Step 4] Random Forest (100트리) 학습 & LDA 성능 비교 (`data/rf_wrench.pkl`)
최초 1회 패키지 설치:
```powershell
uv add numpy scikit-learn
```
학습 및 검증 실행:
```powershell
uv run python Feature_1/Wrench/pc/step4_train_rf.py
```
- **확인 포인트**:
  - 슬라이딩 윈도우 누수를 차단한 블록 분리 검증에서 **Random Forest vs LDA 정확도 비교**
  - 혼동 행렬 및 **센서별 기여도 Top 10 (Feature Importance)** 확인
  - 최종 모델 `Feature_1/Wrench/data/rf_wrench.pkl` 자동 저장

---

### [Step 5 · 완성] 실시간 Random Forest + 5프레임 다수결 → 보조자 원형 화면(GC9A01) 출력
- **터미널 1 (숙련자 Pico)**: `wrench_sender.py` 실행 중 유지
- **터미널 2 (보조자 Pico WH 원형 화면)**:
```powershell
uv run mpremote connect id:E6635C08CB332D2E run Feature_1/Wrench/pico/wrench_receiver.py
```
- **터미널 3 (노트북 실시간 추론 서버)**:
```powershell
uv run python Feature_1/Wrench/pc/step5_realtime_wrench.py
```
- **최종 통과 기준**:
  - 빈손 흔들기 / 렌치 쥐기만 하기에서는 **회색 대기(IDLE)** 유지
  - 실제로 렌치를 앞뒤로 돌리면 `P_RF >= 0.60`이 **0.5초 중 3회 이상** 통과하는 즉시 보조자 GC9A01 원형 화면에 **초록 링 + 렌치 아이콘** 점등!
