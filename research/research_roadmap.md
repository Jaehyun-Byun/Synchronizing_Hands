# Synchronizing Hands — 최신 논문·오픈소스 종합 분석 및 차세대 연구 로드맵

> **문서 목적**: 현재 제작·실시간 무선 스트리밍까지 완료된 **ESP32 전완 암밴드(2-ch sEMG + 4-ch FSR/FMG + 1× 6-axis IMU)**의 물리적 강점과 한계를 기준으로, **2022~2026년 핵심 논문 25편(`[01]`–`[25]`)과 오픈소스·데이터셋**을 선별·평가하고 **다음 연구/개발 단계에서 선택할 수 있는 5대 고임팩트 트랙**을 정리한 검토서입니다.
>
> **폴더 구성**:
> - 본 로드맵 문서: `research/research_roadmap.md`
> - 다운로드된 논문 PDF 모음 (17편 · 총 150.8 MB): [`research/papers/`](./papers/) *(각 파일명 앞 두 자리가 본문 레퍼런스 번호 `[01]`–`[25]`와 1:1 일치)*
> - 다운로드된 공개 데이터셋 & 동반 코드 모음 (10종 · 총 1.60 GB): [`research/datasets/`](./datasets/) *(상세 목록·트랙별 매핑은 [`datasets/README.md`](./datasets/README.md) 참조)*

---

## 1. 한눈에 보는 프로젝트 현황 및 센서 포지셔닝

### 1.1 현재 개발 완료 자산 (코드베이스 분석 기반)

우리 프로젝트(`README.md`, `firmware/README.md`, `firmware/armband_sender/armband_sender.ino`, `app/config.py`)는 이미 단순 시제품 수준을 넘어 **체계적인 실시간 웨어러블 파이프라인**을 갖추고 있습니다.

| 구성 요소 | 현재 구현 사양 | 코드/문서 위치 | 연구적 강점 |
| :--- | :--- | :--- | :--- |
| **하드웨어 & 펌웨어** | ESP32(LoLin32 Lite) 듀얼코어: Core 0 정밀 1 kHz 샘플링, Core 1 Wi-Fi UDP 50 Hz `E2`(154B) 패킷 송신 (USB 시리얼 폴백 포함) + 2단계 진동모터(`PWM_17`)·원형 LCD(`GC9A01`) 배선 완료 | [`firmware/armband_sender/armband_sender.ino`](../firmware/armband_sender/armband_sender.ino), [`lolin32_verified.json`](../hardware/perfboard/out/lolin32_verified.json) | 1 kHz 타이밍 지터 관리, 패킷 시퀀스(`seq`) 기반 끊김 보간 구현 완료 |
| **sEMG 2ch** | 굽힘근(GPIO 39) · 폄근(GPIO 36), **1 kHz / 12-bit**, SENIAM 규격 20~450 Hz 4차 Butterworth + 60 Hz 노치(Q=20) | [`app/engine/filters.py`](../app/engine/filters.py), [`app/engine/grip.py`](../app/engine/grip.py) | **주파수 스펙트럼(20~450 Hz)이 온전히 보존**되어 근피로(MDF/MNF) 및 동작 직전 의도(EMD) 계측 가능 |
| **FSR(FMG) 4ch** | 전완 둘레 4방위(45°·135°·225°·315°, GPIO 32~35), **100 Hz / 10-bit**, 10 kΩ 풀다운 | [`app/engine/grip.py`](../app/engine/grip.py), [`app/config.py`](../app/config.py) | 땀·피부 임피던스 변화에 무관한 **드리프트 없는 기계적 근부피 압력** 계측 |
| **IMU 1개 (6축)** | MPU-6050(±4g, ±500 dps, 44 Hz DLPF), **100 Hz**, 3D PCA 주축(`r_uni`), 중력 분리, 강체 **회전 반경(`lever_cm`)** | [`app/engine/motion.py`](../app/engine/motion.py) | 렌치 vs 드라이버를 물리적으로 분리하는 독창적 회전반경 특징 + 팔 자세(`grav_x,y,z`) 보유 |
| **SW & 검증 체계** | 5초 개인 보정, 이중창(0.25s + 0.8~1.5s), 블록 시간분할 검증, Random Forest, 실시간 웹 대시보드, 물리 시뮬레이터(`sim/`) | [`app/engine/features.py`](../app/engine/features.py), [`app/engine/model.py`](../app/engine/model.py), [`app/engine/presets.py`](../app/engine/presets.py) | **`W1`(손끝 FSR 포함)과 `E2`(암밴드 단독) 패킷 구조가 이미 공존**하여 교차 모달 학습 실험에 즉시 활용 가능 |

---

### 1.2 우리 센서 조합(2 EMG + 4 FMG + 1 IMU)으로 "되는 것" vs "어려운 것"

```mermaid
flowchart LR
    subgraph Armband["현재 완성된 ESP32 암밴드 (3종 이종 모달리티)"]
        EMG["2-ch sEMG @ 1 kHz\n전기적 신경 활성 · 50~100ms 선행 · 주파수 피로"]
        FMG["4-ch FSR / FMG @ 100 Hz\n기계적 근부피 팽창 · 땀/드리프트 강건 · 정적 파지"]
        IMU["1x 6-axis IMU @ 100 Hz\n자세(중력) · 회전축/반경 · 충격/미세떨림"]
    end

    subgraph Strong["높은 성공 가능성 (핵심 타겟)"]
        S1["공구/작업 동작 및 상황 맥락 인식\n(렌치/드라이버/받치기/누르기/망치/체결 강도)"]
        S2["실시간 근피로 및 작업 부하 추정\n(sEMG 주파수 하락 + sEMG/FMG 효율비 + 떨림)"]
        S3["암밴드 단독 연속 파지력 및 2~3축 손끝 압력 추정\n(학습 시 손끝 FSR 특권 정보 활용)"]
        S4["협업 의도 선제 예측 및 보조자 동기화\n(숙련자 상태/피로 -> 보조자 화면/진동)"]
    end

    subgraph Hard["물리적 한계 (과도한 기대 지양)"]
        H1["비제약 21자유도 개별 손가락 미세 타이핑\n(약지/소지 독립 미세 각도는 8~16ch HD-sEMG 영역)"]
        H2["보정 없는 100% 제로샷 타인 일반화\n(소량 개인화/적응 전략이 현실적)"]
    end

    EMG --> S1 & S2 & S3 & S4
    FMG --> S1 & S2 & S3
    IMU --> S1 & S2 & S4
```

**핵심 학술적 포지션**: 우리 암밴드의 **sEMG(전기) + FMG(기계) + IMU(운동학)** 3종 융합은 2024~2026년 최신 문헌(`[01]`, `[02]`, `[03]`, `[04]`)에서 **저채널 웨어러블의 한계(전극 밀림·땀·자세 변화·근피로)를 정면으로 돌파하는 가장 이상적인 조합**으로 평가받고 있습니다. 특히 **이미 1 kHz sEMG를 확보**하고 있다는 점은 저속(50~200 Hz) 포락선만 읽는 일반 보드 대비 **근피로 주파수 분석과 사전 의도 예측에서 압도적인 우위**를 줍니다.

---

## 2. 최신 핵심 논문 및 연구 동향 정밀 필터링 (`[01]`–`[25]`)

선별한 핵심 논문 25편을 **5대 연구 축**으로 분류하고, **적합도(★★★ 즉시 적용 가능 / ★★☆ 확장·참고)** 및 **로컬 PDF 파일 링크**를 함께 정리했습니다.

---

### 축 ① 멀티모달 융합 (sEMG + FMG + IMU) & 저채널 암밴드 설계 (`[01]`–`[07]`)

| Ref | 적합도 | 논문 (저자, 연도, 학회/저널) | 센서 구성 | 핵심 방법론 및 정량 성과 | 우리 프로젝트 적용 포인트 | PDF |
| :---: | :---: | :--- | :--- | :--- | :--- | :---: |
| **[01]** | **★★★** | **A Multimodal Bracelet to Acquire Muscular Activity and Gyroscopic Data to Study Sensor Fusion for Intent Detection**<br>Andreas et al., **2024**, *Sensors* | FMG 24ch + sEMG 6ch + IMU 6축 | Random Forest로 3종 모달리티 조합 비교. **3종 융합 시 오분류율이 sEMG 단독 대비 37%, FMG 단독 대비 22% 감소** | 우리 시스템(sEMG+FMG+IMU + RF) 구조의 **가장 직접적인 학술적 근거**. 모달리티별 Ablation 실험 설계 모델로 그대로 차용 | [PDF](./papers/01_Andreas_2024_Multimodal_Bracelet_FMG_sEMG_IMU.pdf) |
| **[02]** | **★★★** | **The effects of limb position and grasped load on hand gesture classification using EMG, FMG, and their combination**<br>Young et al., **2025**, *PLoS ONE* | sEMG + FMG 동시 계측 (공개 DB) | 다양한 팔 자세(Limb Position)와 물체 무게(Grasped Load) 조건에서 EMG vs FMG vs 융합 성능 체계 비교 | **Zenodo 공개 데이터셋(`BEAR-Labs/EMG-FMG-Data`) 제공**! 우리 파이프라인 사전 검증용 외부 벤치마크로 즉시 활용 | [PDF](./papers/02_Young_2025_Limb_Position_Grasped_Load_EMG_FMG.pdf) |
| **[03]** | **★★★** | **On the Benefit of FMG and EMG Sensor Fusion for Gesture Recognition Using Cross-Subject Validation**<br>Rohr et al., **2025**, *IEEE TNSRE* | 압전 FMG + sEMG (13명, 66동작) | 개인차가 극심한 Cross-Subject 환경에서 FMG+EMG 융합이 단일 모달리티 대비 평균 정확도를 약 42% 향상함을 입증 + `GREFTUD` DB 공개 | 5초 개인 보정 이후 **새로운 착용자(보조자·다른 작업자)에게 빠르게 일반화**하는 특징 정규화 및 융합 근거 | [DOI](https://doi.org/10.1109/TNSRE.2025.3543649) *(브라우저 OA)* |
| **[04]** | **★★☆** | **Advances in electromyography armbands for gesture recognition and multimodal fusion**<br>Zhang et al., **2026 (Jan)**, *iScience* | 종합 서베이 (sEMG + IMU/FMG/MMG/EIT) | 최신 sEMG 암밴드 하드웨어·신호처리·멀티모달 융합 로드맵과 땀·전극 이동·저전력 과제 총정리 | 논문/발표 자료의 **Related Work 및 연구 동기 작성용 최신 서베이 레퍼런스** | [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC12818089/) *(브라우저 OA)* |
| **[05]** | **★★☆** | **Assessment of Low-Density Force Myography Armband for Classification of Upper Limb Gestures**<br>Rehman et al., **2023a**, *Sensors* | 저밀도 FSR FMG 암밴드 | 저밀도(Low-Density) FSR 암밴드의 최적 채널 수(7ch 최적) 및 샘플링 속도 정량 평가 | 현재 4ch FSR의 샘플링(100 Hz) 타당성 검증 및 채널 증설 검토 시 근거 | [PDF](./papers/05_Rehman_2023_Assessment_Low_Density_FMG_Armband.pdf) |
| **[06]** | **★★☆** | **A Wearable Force Myography-Based Armband for Recognition of Upper Limb Gestures**<br>Rehman et al., **2023b**, *Sensors* | 3D 프린팅 FSR 하우징 암밴드 | 균등 배치 FSR 하우징으로 비장애인·절단 장애인 모두 ~95.4% 분류 달성 | `hardware/3d_models/EMG 결착 개선안`의 **FSR 압력 전달 기구 설계 개선**에 직접 참고 | [PDF](./papers/06_Rehman_2023_Wearable_FMG_Armband_Upper_Limb.pdf) |
| **[07]** | **★★☆** | **MyoProBand: A Modular Multimodal Wearable for Forearm sEMG and Contextual Sensing**<br>Montañez-Becerra et al., **2026**, *Sensors* | 모듈형 전완 sEMG + 맥락 센서 | 일상·작업 환경의 맥락 센싱을 위한 모듈형 전완 웨어러블 하드웨어/펌웨어 아키텍처 제시 | 우리 ESP32 암밴드의 **모듈성·실시간 전송·착용성 평가 프로토콜** 벤치마킹 | [PDF](./papers/07_MontanezBecerra_2026_MyoProBand_Modular_sEMG_Contextual.pdf) |

---

### 축 ② 암밴드 단독 공구·작업·맥락(Context) 인식 & 협업(HHC/HRC) 동기화 (`[08]`–`[12]`)

| Ref | 적합도 | 논문 (저자, 연도, 학회/저널) | 대상 작업 / 센서 | 핵심 아이디어 및 인사이트 | 우리 프로젝트 적용 포인트 | PDF |
| :---: | :---: | :--- | :--- | :--- | :--- | :---: |
| **[08]** | **★★★** | **Why Personalization Matters: Cross-Subject Challenges in EMG-IMU-based HRI Activity Recognition**<br>Carminati et al., **2026 (Aug)**, *arXiv* | **조절 렌치 · 십자 드라이버 · 전동 드라이버** 조작 (전완 EMG+IMU) | 산업용 공구 조작 인식에서 Cross-Subject 성능 급락 원인을 분석하고, **최소 개인화(Personalization)**의 결정적 효과를 입증 | 우리 `WRENCH` / `DEMO7` 타겟과 **도구 목록이 거의 100% 일치**! 현재의 5초 개인 보정 + 소량 개인 데이터 학습 철학의 타당성과 확장 방향 확인 | [PDF](./papers/08_Carminati_2026_Why_Personalization_Matters_EMG_IMU_HRI.pdf) |
| **[09]** | **★★★** | **Ergonomic human-robot collaboration in industry: A review**<br>Lorenzini, Lagomarsino, Fortini, Gholami & Ajoudani, **2023**, *Frontiers in Robotics and AI* | 산업 협업 조립 (전완 EMG + IMU) | 작업자의 실시간 내부 상태(힘·자세·근피로)를 웨어러블로 계측해 **협업 주체의 보조 수준을 동적으로 조절(Adaptive Assistance)**하는 통합 프레임워크 | Synchronizing Hands의 본질인 **"숙련자-보조자 2인 협업"**을 단순 동작 표시에서 **부하·피로·단계 기반 선제적 협업 동기화**로 격상시키는 이론적 기둥 | [PDF](./papers/09_Lorenzini_Ajoudani_2023_Ergonomic_HRC_Industry_Review.pdf) |
| **[10]** | **★★☆** | **Worker Activity Recognition in Smart Manufacturing Using IMU and sEMG Signals with CNNs**<br>Tao et al., **2018**, *Procedia Manufacturing* | 6대 조립 공구(**렌치, 드라이버, 전동드라이버, 망치, 부품잡기, 대기**) | 전완 IMU+sEMG를 CNN으로 분류해 스마트 제조 작업자 활동 인식(85~95%+) 및 공정 누락 방지(Poka-Yoke) | [`action_groups.json`](../app/hub/action_groups.json)의 그룹 A·B·C(받치기/렌치/드라이버/들기/망치) 확장 시 표준 비교 기준 | [DOI](https://doi.org/10.1016/j.promfg.2018.07.152) *(브라우저 OA)* |
| **[11]** | **★★☆** | **Action Recognition in Manufacturing Assembly using Multimodal Sensor Fusion**<br>Al-Amin et al., **2019**, *Procedia Manufacturing* | 조립 공정 멀티모달 융합 (EMG+IMU+비전) | 데이터·특징·결정 레벨 융합을 비교해 복합 조립 행동 인식 성능 극대화 | 다중 센서 융합 레벨(초기 특징 결합 vs 후기 확률 결합) 설계 참고 | [DOI](https://doi.org/10.1016/j.promfg.2020.01.288) *(브라우저 OA)* |
| **[12]** | **★★☆** | **A generic non-invasive neuromotor interface for human-computer interaction**<br>Kaifosh & Reardon (Meta Reality Labs), **2025**, *Nature* | sEMG 손목 밴드 (300명+, 100시간+ 공개 DB) | 대규모 사전학습으로 무보정(Zero-shot) 범용 디코딩 구현 + **소량 개인 데이터 미세조정만으로 성능 +16~30% 추가 향상** | 향후 다수 사용자 데이터를 모았을 때 **"범용 베이스 모델 + 10초 개인화 어댑터"** 아키텍처 설계의 표준 모델 | [PDF](./papers/12_Kaifosh_Reardon_2025_Generic_Neuromotor_Interface_Nature.pdf) |

---

### 축 ③ 근피로(Muscle Fatigue) & 인체공학 작업 부하 측정 (`[13]`–`[14]`)

> **우리 암밴드만의 킬러 기회**: sEMG(1 kHz)와 FMG(100 Hz)를 **동일한 전완에 함께 달고 있는 시스템**은 근피로 측정에 있어 교과서적인 물리적 장점을 가집니다. 근육이 피로해지면 **같은 힘(FMG 일정)을 유지하기 위해 신경이 더 많은 운동 단위를 동원하므로 sEMG 진폭(RMS)은 커지고 중앙주파수(MDF/MNF)는 낮아집니다.**

| Ref | 적합도 | 논문 (저자, 연도, 학회/저널) | 핵심 메커니즘 | 정량적 인사이트 | 우리 프로젝트 적용 포인트 | PDF |
| :---: | :---: | :--- | :--- | :--- | :--- | :---: |
| **[13]** | **★★★** | **A Hybrid sEMG-FMG Sensor Fusion Approach Under Muscle Fatigue Using Cascade Fuzzy Forest**<br>Fang et al., **2025**, *IEEE Trans. Fuzzy Systems* | 근피로 누적 시 발생하는 sEMG 신호 왜곡을 FMG의 기계적 안정성으로 보완(Cascade Fuzzy Forest) | **근피로 상태에서 sEMG 단독 분류 정확도가 무너질 때 FMG 융합으로 강건성 유지** | 장시간 작업 시 **① 피로해도 동작 인식이 안 무너지게 보호**하면서 **② 동시에 피로도를 추정**하는 이중 목적 아키텍처에 직결 | [DOI](https://doi.org/10.1109/TFUZZ.2024.3505260) *(유료)* |
| **[14]** | **★★★** | **Integrated Iontronic FMG-sEMG Sensing for Decoding Muscle Activation Mechanisms and Force Assessment**<br>Zou et al., **2025**, *Advanced Healthcare Materials* (`iFEMG`) | 동일 부위의 전기적 활성(sEMG)과 기계적 팽창(FMG)을 동시 계측해 근수축 효율·힘·피로 해독 | 전기-기계 커플링(Electromechanical Coupling) 분리를 통해 땀·임피던스 잡음과 실제 근피로를 구분 | 추가 하드웨어 없이 우리 코드([`filters.py`](../app/engine/filters.py)의 1 kHz 출력)에서 **`MNF/MDF` + `sEMG_RMS / FMG` 효율비 + `IMU 8~12 Hz Tremor`** 3지표로 실시간 근피로 지수 즉시 구현 가능 | [DOI](https://doi.org/10.1002/adhm.202500843) *(유료)* |

---

### 축 ④ 창의적 응용: "학습 시 특권 정보(손끝 FSR / 비전) → 추론 시 암밴드 단독" (`[15]`–`[23]`)

사용자가 제안한 **"학습할 때만 손끝에 FSR을 달아두고, 실전에서는 암밴드만으로 손끝 압력을 추정하는 아이디어"**는 학계에서 **Privileged Information(특권 정보 학습)** 및 **Cross-Modal Teacher-Student Distillation(교차 모달 증류)**이라는 이름으로 2024~2026년 **가장 폭발적으로 성장 중인 최첨단 연구 패러다임**입니다.

| Ref | 적합도 | 논문 (저자, 연도, 학회/저널) | 학습 시 교사(Teacher) → 추론 시 입력(Student) | 핵심 성과 및 방법론 | 우리 프로젝트 적용 포인트 | PDF |
| :---: | :---: | :--- | :--- | :--- | :--- | :---: |
| **[15]** | **★★★** | **PI-EMG: Enhancing Surface Electromyographic Decoding using Privileged Information**<br>Lee et al., **2026 (Dec)**, *arXiv:2612.26306* | **학습 시에만 특권 정보(초기 자세·보조 상태·메타데이터) 제공** → 추론 시 sEMG 단독 | 다중 과제 학습(Multi-task) + 특권 정보 보조 타깃으로 미학습 사용자의 디코딩 오차 크게 감소 | **사용자 아이디어의 이론적 프레임워크!** 학습 시 손끝 FSR 4ch를 **① 직접 회귀 타깃**이자 **② 동작 분류기의 보조 학습 타깃(Auxiliary Head)**으로 쓰면 암밴드 단독 분류와 압력 추정이 동시 강화 | [PDF](./papers/15_Lee_2026_PI_EMG_Privileged_Information.pdf) |
| **[16]** | **★★★** | **Wrist2Finger: Sensing Fingertip Force for Force-Aware Hand Interaction with a Ring-Watch Wearable**<br>Xiao et al., **2025**, *ACM UIST 2025* (*arXiv:2510.04122*) | 학습 시 손끝 힘/자세 계측 → 손목 sEMG + 반지 IMU (및 경량 증류 경로) | Dual-Branch Cross-Modal Attention으로 3D 손가락 자세와 **연속 손끝 힘 동시 추정(RMSE ≈ 0.213, r = 0.76)**. 다채널 교사→경량 학생 증류 제시 | 손끝 압력을 **연속 회귀(Regression)**하는 손실 함수, 평가 지표(RMSE, Pearson $r$, $R^2$), 교차 모달 Attention 구조 설계 참고 | [PDF](./papers/16_Xiao_2025_Wrist2Finger_Fingertip_Force_UIST.pdf) |
| **[17]** | **★★★** | **EchoForce: Continuous Grip Force Estimation from Skin Deformation Using Active Acoustic Sensing on a Wristband**<br>Mahmoodi et al., **2025**, *ACM ISWC 2025* (*arXiv:2507.20437*) | 학습 시 악력계 힘 → 추론 시 손목/전완 피부 변형 단독 | 전완 굴곡근 피부 변형만으로 다양한 손 자세·세션 변화에서도 안정적 연속 파지력 추정 | 우리 4-ch FSR(FMG)이 계측하는 물리량이 정확히 **전완 피부 변형**이므로, 자세 변화(IMU 중력)를 조건부 입력으로 넣어 파지력 회귀 정확도를 높이는 실험 설계에 직결 | [PDF](./papers/17_Mahmoodi_2025_EchoForce_Continuous_Grip_Force_ISWC.pdf) |
| **[18]** | **★★★** | **ViMoWear: Visual Motion-Guided sEMG-IMU Representation Learning for Subject-Independent Thumb Gesture Recognition**<br>Zhong et al., **2026 (Sep)**, *arXiv:2609.27595* | **학습 시 카메라(비전 모션)** 교사 → **추론 시 카메라 없이 sEMG+IMU 단독** | 시각 모션 표현으로 sEMG-IMU 인코더를 정렬 학습시켜 **타인 일반화(Subject-Independent)** 대폭 개선 | **손끝 FSR뿐 아니라 노트북 웹캠 + MediaPipe Hand(추가 비용 0원!)**를 학습 시 교사로 쓰면, 추론 시 암밴드만으로 손가락 굽힘·포즈까지 추정 가능 | [PDF](./papers/18_Zhong_2026_ViMoWear_Visual_Motion_Guided_sEMG_IMU.pdf) |
| **[19]** | **★★☆** | **ActionSense: A Multimodal Dataset and Recording Framework for Human Activities Using Wearable Sensors in a Kitchen Environment**<br>DelPreto et al. (MIT CSAIL), **2022**, *NeurIPS* | **촉각 글러브(손끝/손바닥 압력) + 전완 EMG + IMU** 동시 계측 | 일상/도구 조작 중 촉각 글러브와 전완 근전도·관성을 완벽 동기화 기록 | "글러브 압력을 전완 EMG+IMU만으로 복원"하는 **오프라인 사전 검증용 최고의 공개 데이터셋** | [PDF](./papers/19_DelPreto_2022_ActionSense_MIT_CSAIL_NeurIPS.pdf) |
| **[20]** | **★★☆** | **emg2pose: A Large and Diverse Benchmark for Surface Electromyographic Hand Pose Estimation**<br>Salter et al. (Meta), **2024**, *NeurIPS* | 학습 시 다중 카메라 3D 손 포즈 → 추론 시 손목 sEMG 단독 | 193명+ 대규모 벤치마크로 웨어러블만으로 연속 3D 손 관절 복원 파이프라인 공개 | 현재 웹 대시보드([`hand3d.js`](../app/dashboard/hand3d.js))의 3D 손 모델을 **실시간 암밴드 신호로 연속 구동**하는 아키텍처 참고 | [PDF](./papers/20_Salter_2024_emg2pose_Hand_Pose_Benchmark_NeurIPS.pdf) |
| **[21]** | **★★☆** | **EgoEMG: A Multimodal Egocentric Dataset with Bilateral EMG and Vision for Hand Pose Estimation**<br>Xi et al., **2026 (May)**, *arXiv:2605.05712* | 학습 시 양손 sEMG + 1인칭 비전 → 3D 손 포즈 추정 | 양손 협업 조작 환경에서의 sEMG+IMU+비전 교차 모달 벤치마크 | 향후 양손/2인 협업 확장 시 동기화 및 포즈 추정 파이프라인 레퍼런스 | [PDF](./papers/21_Xi_2026_EgoEMG_Bilateral_EMG_Vision_Hand_Pose.pdf) |
| **[22]** | **★★☆** | **Assessment of a Wearable Force- and Electromyography Device and Comparison of the Related Signals for Myocontrol**<br>Connan, Ruiz Ramírez, Vodermayer & Castellini, **2016**, *Frontiers in Neurorobotics* | 전완 FSR(FMG) + sEMG 하이브리드 암밴드 | FMG와 sEMG의 손가락 힘/제스처 디코딩 성능 및 신호 안정성 직접 비교(FMG의 정적 안정성 입증) | 저채널 FMG+sEMG 회귀 베이스라인(Ridge/SVR) 및 신호 특성 비교의 고전적 기준 | [PDF](./papers/22_Connan_Castellini_2016_Wearable_FMG_EMG_Myocontrol.pdf) |
| **[23]** | **★★☆** | **A wearable low-cost device based upon Force-Sensing Resistors to detect single-finger forces**<br>Castellini & Ravindra, **2014**, *IEEE BioRob* | 저가형 전완 FSR 밴드 → 단일 손가락 힘 연속 회귀 | 전완 둘레 FSR 밴드만으로 개별 손가락 힘 회귀가 물리적으로 성립함을 최초 정량 입증 | 저비용 FSR 암밴드 기반 손가락 힘 추정의 시초 논문 | [DOI](https://doi.org/10.1109/BIOROB.2014.6913776) *(유료)* |

---

### 축 ⑤ 재착용(Donning/Doffing) · 개인차 극복 · 엣지 경량화 (`[24]`–`[25]`)

| Ref | 적합도 | 논문 (저자, 연도, 학회/저널) | 해결하려는 문제 | 핵심 기법 | 우리 프로젝트 적용 포인트 | PDF |
| :---: | :---: | :--- | :--- | :--- | :--- | :---: |
| **[24]** | **★★★** | **SpGesture: Source-Free Domain-adaptive sEMG-based Gesture Recognition with Jaccard Attentive SNN**<br>Guo et al., **2024**, *NeurIPS 2024* | 재착용·자세 변화로 인한 분포 이동(Domain Shift) + 엣지 저전력 | 원본 학습 데이터 없이 타겟 세션의 소량/비지도 신호만으로 적응하는 **SFDA** + SNN | **기존 모델(`.pkl`)을 그대로 두고 오늘 착용한 5~10초 데이터만으로 즉시 적응**시키는 온라인 적응 파이프라인 아이디어 | [PDF](./papers/24_Guo_2024_SpGesture_SFDA_sEMG_NeurIPS.pdf) |
| **[25]** | **★★☆** | **Reliable Source-Free Domain Adaptation for Cross-User Myoelectric Pattern Recognition**<br>Zhang et al., **2024**, *IEEE Sensors Journal* | 타인/다른 날 전완 밴드 성능 저하 | 불확실성(신뢰도)이 높은 예측만 선별해 의사 라벨(Pseudo-label)로 모델을 점진적 자기 적응 | 대시보드 실시간 스트림에서 **확신도 높은 구간(`IDLE`·명확한 `WRENCH`)을 자동 수집해 기준선 드리프트 보정**에 응용 | [DOI](https://doi.org/10.1109/JSEN.2024.3475818) *(유료)* |

---

## 3. 바로 활용할 수 있는 오픈소스 라이브러리 · 데이터셋 · 엣지 도구

| 구분 | 프로젝트 / 저장소 | 관련 논문 | 핵심 기능 | 우리 프로젝트 연결 방법 | 도입 우선순위 |
| :--- | :--- | :---: | :--- | :--- | :---: |
| **EMG/IMU Python 프레임워크** | [**LibEMG**](https://github.com/LibEMG/libemg) (`LibEMG/libemg`) | - | 실시간 sEMG/IMU 필터링, 30+ 특징 추출(TD, AR, 주파수/피로 지표), 분류기, 온라인 폐루프 평가 | [`app/engine/grip.py`](../app/engine/grip.py)의 7개 EMG 특징을 넘어 **주파수 영역 피로 특징(MNF/MDF/SMR) 및 AR 계수**를 빠르게 벤치마킹·차용 | **1순위 (즉시)** |
| **ESP32 온디바이스 ML** | [**emlearn**](https://github.com/emlearn/emlearn) (`emlearn/emlearn`) | - | `scikit-learn`의 **`RandomForestClassifier` / `MLP`를 동적 메모리 할당 없는 순수 C99 코드로 자동 변환** | [`app/engine/model.py`](../app/engine/model.py)의 학습된 RF 모델을 **ESP32 Core 1에 직접 탑재** → 노트북 없이 암밴드 단독 추론 및 진동/LCD 즉각 트리거 | **1순위 (즉시)** |
| **EMG+FMG 공개 데이터셋** | [**BEAR-Labs/EMG-FMG-Data**](https://github.com/BEAR-Labs/EMG-FMG-Data) ([Zenodo 15420178](https://zenodo.org/records/15420178)) | `[02]` | 2025년 *PLoS ONE* 동시 sEMG+FMG 데이터셋 (다양한 팔 자세 + 파지 하중 포함) | 자세·하중 변화에 강건한 **sEMG+FMG 융합 모델 및 피로/힘 추정 알고리즘의 외부 벤치마크** | **1순위 (즉시)** |
| **촉각글러브+EMG+IMU DB** | [**MIT CSAIL ActionSense**](https://action-sense.csail.mit.edu) | `[19]` | 촉각 글러브(손끝 압력) + 전완 EMG + IMU 동시 동기화 작업 데이터 | **"손끝 FSR 교사 → 암밴드 단독 추론"** 프로토타입을 하드웨어 재결선 전에 Python으로 먼저 검증 | **2순위 (단기)** |
| **대규모 손포즈 벤치마크** | [**facebookresearch/emg2pose**](https://github.com/facebookresearch/emg2pose) | `[20]` | Meta Reality Labs *NeurIPS 2024* 대규모 손목 sEMG → 3D 손 관절 포즈 코드·데이터 | 1D-CNN / TCN / ResNet 시계열 디코더 아키텍처 및 포즈 손실함수 레퍼런스 | **2순위 (중기)** |
| **표준 근전도+힘 DB** | [**Ninapro**](https://ninapro.hevs.ch/) (DB2, DB5, DB7) | - | sEMG + IMU + 데이터 글러브 + 손가락 힘(Force) 표준 다중 DB | DB2(힘 패턴), DB5(저가형 Myo 200Hz+IMU)로 저채널 모델 비교 평가 | **2순위 (중기)** |
| **ESP32 엣지 NN 참고** | [**GestureDetectionNN-Esp32**](https://github.com/FrozenAssassine/GestureDetectionNN-Esp32) / [**MotionSense-ESP**](https://github.com/TheZeroHz/MotionSense-ESP) | - | PyTorch/TFLite 모델을 ESP32 C++ 헤더로 내보내 실시간 추론하는 전체 예제 | 향후 RF를 넘어 1D-CNN/경량 MLP를 ESP32로 포팅할 때 펌웨어 구조 레퍼런스 | **3순위 (선택)** |

---

## 4. Synchronizing Hands를 위한 5대 창의적 연구·개발 트랙 제안

### 한눈에 보는 트랙 비교 매트릭스

| 트랙 | 핵심 컨셉 | 주요 기반 논문 | 하드웨어 추가 | 난이도 | 학술 독창성 | 데모 임팩트 | 추천 시점 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **트랙 A** *(사용자 제안 심화)* | **학습 시 손끝 FSR(또는 웹캠) 특권 정보 → 추론 시 암밴드 단독 손끝 압력·파지력 추정** | `[15]`, `[16]`, `[17]`, `[18]`, `[19]`, `[22]` | 학습 때만 임시 부착 (추론 시 **0**) | 중 | ★★★★★ | ★★★★★ | **핵심 주력 (1~2개월)** |
| **트랙 B** *(즉시 착수 가능)* | **1 kHz sEMG × 100 Hz FMG 전기-기계 비율 기반 실시간 근피로 & 부하 모니터링** | `[01]`, `[09]`, `[13]`, `[14]` | **0 (현재 장비 그대로)** | 하~중 | ★★★★☆ | ★★★★★ | **즉시 착수 (1~2주)** |
| **트랙 C** *(프로젝트 본질 강화)* | **작업 맥락(볼트 체결 강도·작업 단계) 추정 & EMD 기반 선제적 협업 동기화** | `[08]`, `[09]`, `[10]`, `[11]` | **0 (현재 장비 그대로)** | 중 | ★★★★☆ | ★★★★☆ | **단기~중기 (3~4주)** |
| **트랙 D** *(실전 신뢰성 필수)* | **재착용(슬리브 회전)·팔 자세 변화 극복: 순환 증강 + IMU 자세 보정 + 15초 Few-Shot 적응** | `[02]`, `[03]`, `[08]`, `[12]`, `[24]`, `[25]` | **0 (현재 장비 그대로)** | 중 | ★★★☆☆ | ★★★★☆ | **병행 필수 (2주)** |
| **트랙 E** *(시스템 완성)* | **ESP32 온디바이스 추론(`emlearn`) + 암밴드↔보조자 직접 통신(ESP-NOW) & 햅틱 피드백** | `[06]`, `[07]` | 기존 퍼프보드 2단계 부품(모터/LCD) | 중 | ★★★☆☆ | ★★★★☆ | **후속 확장 (2개월+)** |

---

### 트랙 A. [가장 독창적] "Train with Tips, Deploy with Armband" — 특권 정보 기반 손끝 압력 & 파지력 추정

> **왜 이 아이디어가 강력한가?**: 현장 작업자는 손끝에 센서 장갑을 끼면 촉감이 무뎌지고 내구성이 떨어져 실사용을 꺼립니다. 반면 **학습/보정 세션 3분 동안만 손끝 FSR(또는 압력 패드)을 끼고, 실제 작업 때는 맨손 + 전완 암밴드만으로 손끝 압력과 파지 상태를 복원**할 수 있다면 착용성과 촉각 정밀도를 동시에 잡는 최고 수준의 기여가 됩니다(`[15]`, `[16]`, `[17]`, `[18]`).

```mermaid
flowchart TD
    subgraph Train["1단계: 학습 / 보정 세션 (약 3분 · 특권 정보 활용)"]
        T_Arm["암밴드 입력 X\n(2 EMG + 4 FMG + 1 IMU)"] --> Enc["공유 인코더\n(Feature / 경량 1D-CNN or TCN)"]
        T_Tip["임시 손끝 FSR 4ch (또는 웹캠 MediaPipe)\n= 특권 정보 Y_tip"] -.-> Loss1["손실 1: 손끝 압력/파지력 회귀 손실"]
        T_Act["동작/작업 라벨 Y_act"] -.-> Loss2["손실 2: 동작/맥락 분류 손실"]
        Enc --> Head1["Head 1: 손끝 압력 추정기"] --> Loss1
        Enc --> Head2["Head 2: 동작/상황 분류기"] --> Loss2
    end

    subgraph Infer["2단계: 실전 추론 (맨손 · 암밴드 단독 E2 패킷)"]
        I_Arm["암밴드 단독 입력 X\n(손끝 센서 완전히 제거!)"] --> Enc2["학습된 공유 인코더"]
        Enc2 --> Out1["추정된 손끝 압력 및 파지력\n(예: 엄지/검지/전체 파지 강도 0~100%)"]
        Enc2 --> Out2["향상된 동작/작업 맥락 인식\n(물리적으로 근거 있는 표현 학습 효과!)"]
    end
```

* **물리적 현실성을 고려한 3단계 타겟 설계 (실패 방지 전략)**:
  * **Tier 1 (확실한 고성능, 목표 $R^2 > 0.85$)**: **연속 총 파지력(Total Grip Force)** & **엄지-검지 정밀 집기력(Pinch Force)** 2채널 연속 회귀(`[17]`, `[22]`).
  * **Tier 2 (높은 차별성)**: **손끝 압력 분포 프로필(Dominant Contact Pattern)** 추정 — "엄지 집중 밀기(`c_tip` 높음) vs 엄지·검지 집기(`n_tip=2`) vs 전체 손바닥 파지(`n_tip=4`)"를 암밴드만으로 복원(`[16]`).
  * **Tier 3 (Multi-Task 시너지 — `[15]` 방식)**: 손끝 압력 추정 자체를 **동작 분류기의 보조 학습 목표(Auxiliary Reconstruction Head)**로 결합하여, 실전에서 손끝 FSR을 떼어내도 `PRESS_DOWN` vs `SUPPORT_UP` vs `WRENCH(엄지 밀기)`의 구분 성능이 암밴드 단독 학습 대비 크게 상승함을 **Ablation 실험**으로 증명.
* **보너스 확장 (추가 비용 0원)**: 손끝 FSR 대신 **노트북 웹캠 + MediaPipe Hand**를 학습 교사로 연결하면(`[18]` 방식), 추론 시 카메라 없이 암밴드만으로 [`app/dashboard/hand3d.js`](../app/dashboard/hand3d.js) 3D 손 모델을 연속 구동 가능.
* **기존 코드베이스 즉시 연결**: [`app/link/packets.py`](../app/link/packets.py)가 이미 `W1`(FMG+Tip+EMG+IMU)과 `E2`(FMG+EMG+IMU)를 모두 지원하므로, 학습 녹화 시 손끝 FSR 4개를 임시 연결해 `tip[4]`를 Ground Truth로 저장하고 추론 시 `tip` 없이 예측하는 구조가 기존 코드와 100% 자연스럽게 맞물림.

---

### 트랙 B. [즉시 착수 · 추가 하드웨어 0] 전기-기계 비율(sEMG/FMG) 기반 실시간 근피로 & 부하 모니터링

* **3중 융합 근피로 지표 (Multimodal Fatigue Index, MFI)** (`[13]`, `[14]`):
  1. **sEMG 스펙트럼 하향 이동 (`MDF`, `MNF`, `Dimitrov FI`)**: [`app/engine/filters.py`](../app/engine/filters.py)의 1 kHz 신호(20~450 Hz)에 1~2초 창 Welch PSD/FFT를 적용해 중앙주파수(MDF) 하락률 추적.
  2. **전기-기계 효율비 (`EMI = sEMG_RMS / (FMG_mean + ε)`)**: 근육이 지쳐 같은 기계적 압력(FMG)을 버티기 위해 전기 활성(EMG)이 급증하는 현상을 포착 → **sEMG+FMG 동시 암밴드만의 독보적 차별점**.
  3. **IMU 미세 떨림 에너지 (`Tremor 8–12 Hz`)**: 100 Hz 가속도/자이로에서 8~12 Hz 대역 에너지를 추출해 정적 유지(`SUPPORT_UP`, `GRIP_STILL`) 시 생리적 근피로 떨림 포착.
* **협업 시나리오 연계 (`[09]`)**: 숙련자가 무거운 부품을 받칠 때 근피로 지수가 임계치에 도달하면, 숙련자가 말로 요청하기 전에 **보조자 손목 원형 화면에 "피로 경고 · 지지 교대 필요" 알림 + 진동** 자동 전송.

---

### 트랙 C. [프로젝트 본질 심화] 계층적 작업 맥락(Context) 추정 & 선제적 협업 동기화

* **계층 1 (미시 동작 · 0.25~1.5 s)**: 현재 동작 + 추정 파지력 + 팔 자세 + 근피로도(`[08]`, `[10]`).
* **계층 2 (거시 작업 맥락 · 5~60 s, HMM / 경량 TCN)**:
  * **볼트 체결 강도(Loose → Snug → Tight) 판별**: [`app/README.md`](../app/README.md)에서 v3가 가장 많이 놓친 **"빡빡한 볼트(작은 각·느림)"**를 **`높은 emg_cci + 높은 fmg_mean + 느린 각속도`** 시그니처로 재정의(`TIGHTENING_FINAL`)해, "마무리 체결 단계 → 보조자가 다음 부품/공구 준비"로 맥락화.
  * **EMD(Electromechanical Delay) 50~100 ms 선제 감지**: sEMG는 물리적 움직임(IMU)보다 50~100 ms 먼저 활성화 → `sEMG 급상승 + FMG 상승 시작` 시점에 Pre-Trigger 상태를 열어 보조자 알림 지연(현재 중앙 1.44s) 단축.

---

### 트랙 D. [실전 완성도 필수] 재착용(슬리브 밀림) · 팔 자세 변화 강건화

1. **4-ch FMG 순환 불변 특징 & 데이터 증강 (`[02]`, `[05]`)**: 45°·135°·225°·315° 링의 ±15° 선형 보간 회전 증강 + 4점 공간 DFT 크기($|F_0|, |F_1|, |F_2|$) 등 회전 불변 특징 추가.
2. **IMU 자세 조건부 FMG 기준선 보정 (`[02]`, `[17]`)**: 회내(`PRESS_DOWN`) vs 회외(`SUPPORT_UP`)에 따른 무부하 FMG 압력 변화를 IMU 중력 벡터(`grav_x, y, z`) 조건부 정규화로 제거.
3. **15초 Few-Shot 프로토타입 적응 (`[08]`, `[12]`, `[24]`, `[25]`)**: 재착용 직후 전체 재학습 없이 대표 동작 1~2회(15초)만으로 특징 분포 정렬(CORAL / Z-score Alignment) 또는 마지막 헤드만 원클릭 미세조정.

---

### 트랙 E. [시스템 확장] 온디바이스 TinyML (`emlearn`) & 스탠드얼론 2인 웨어러블

* 기존 퍼프보드([`lolin32_verified.json`](../hardware/perfboard/out/lolin32_verified.json))의 **진동모터(AO3400A) + 원형 LCD(GC9A01)**와 `emlearn`을 결합:
  * **연구/분석 모드**: ESP32 → Wi-Fi UDP → PC 대시보드(딥러닝, 피로 추세, 손끝 압력 시각화).
  * **현장 스탠드얼론 모드**: `scikit-learn` RF를 `emlearn`으로 C99 변환해 ESP32 Core 1에 탑재하고, **ESP-NOW(저지연 P2P)**로 노트북 없이 숙련자 암밴드 ↔ 보조자 손목밴드 직접 동기화.

---

## 5. 추천 실행 로드맵 및 의사결정 체크리스트

```mermaid
flowchart LR
    P1["Phase 1 (1~2주)\n기반 강화 및 즉시 성과"] --> P2["Phase 2 (3~6주)\n핵심 독창 연구 실증"] --> P3["Phase 3 (2개월+)\n논문/시연 완성도 극대화"]

    P1 --- P1a["1) 트랙 D: 재착용/자세 보정 추가\n2) 트랙 B: 1kHz EMG+FMG 근피로 지표\n3) BEAR-Labs [02] 공개 DB로 벤치마크"]
    P2 --- P2a["1) 트랙 A: 임시 손끝 FSR(또는 웹캠)로\n   특권 학습 데이터 수집 (3~5명)\n2) 암밴드 단독 손끝 압력/파지력 추정\n3) Multi-Task 분류 성능 향상 입증"]
    P3 --- P3a["1) 트랙 C: 작업 단계/볼트 체결 맥락\n2) 숙련자-보조자 2인 협업 User Study\n3) (선택) 트랙 E: emlearn ESP32 이식"]
```

### 팀/연구 방향 확정을 위한 4가지 핵심 질문

1. **최종 목표(Deliverable)의 무게중심**: 학회/저널 논문(트랙 A+B 강력 추천) vs 캡스톤·시제품 시연(트랙 B+C+E 강력 추천)
2. **트랙 A 교사 모달리티 선택**: 임시 손끝 FSR 4ch(직접 촉각력) vs 노트북 웹캠 + MediaPipe(추가 비용 0원, 3D 손 포즈) vs 악력계/로드셀(연속 파지력)
3. **적용 도메인**: 2인 협업 조립·정비 특화(Synchronizing Hands 본래 컨셉) vs 범용 Force-Aware 맨손 인터랙션
4. **피험자 확보 규모**: 1~3명(개인화·Cross-Day 재착용 + 공개 DB `[02]`, `[19]` 보조 검증) vs 8~12명+(Cross-Subject 일반화 정량 검증)

---

## 6. 전체 레퍼런스 목록 및 로컬 PDF 인덱스 (`[01]`–`[25]`)

> **상태 범례**:
> - ✅ **다운로드 완료 (17편)**: [`research/papers/`](./papers/) 폴더에 무결성 검증된 원문 PDF 저장 완료 (클릭하여 바로 열기)
> - 🌐 **브라우저 OA (4편)**: 출판사 오픈액세스 논문이나 자동화 봇 차단(HTTP 403/418/JS 챌린지)이 걸려 있어, 아래 공식 링크를 브라우저로 열어 1클릭 저장 가능 (권장 파일명 기재)
> - 🔒 **유료/기관접속 (4편)**: IEEE/Wiley 구독 저널 논문 — 대학/기관 VPN 접속 후 아래 공식 DOI 링크에서 저장 가능 (권장 파일명 기재)

| Ref | 상태 | 로컬 파일 / 저장 권장 파일명 | 서지 정보 (저자 · 연도 · 제목 · 학회/저널) | 공식 링크 (DOI / URL) |
| :---: | :---: | :--- | :--- | :--- |
| **[01]** | ✅ 23.7 MB | [`01_Andreas_2024_Multimodal_Bracelet_FMG_sEMG_IMU.pdf`](./papers/01_Andreas_2024_Multimodal_Bracelet_FMG_sEMG_IMU.pdf) | D. Andreas, Z. Hou, M. O. Tabak, A. Dwivedi, P. Beckerle (2024). *A Multimodal Bracelet to Acquire Muscular Activity and Gyroscopic Data to Study Sensor Fusion for Intent Detection*. **Sensors**, 24(19), 6214. | https://doi.org/10.3390/s24196214 |
| **[02]** | ✅ 1.3 MB | [`02_Young_2025_Limb_Position_Grasped_Load_EMG_FMG.pdf`](./papers/02_Young_2025_Limb_Position_Grasped_Load_EMG_FMG.pdf) | P. R. Young, K. Hong, E. J. Winslow, G. K. Sagastume, M. A. Battraw, R. S. Whittle, J. S. Schofield (2025). *The effects of limb position and grasped load on hand gesture classification using electromyography, force myography, and their combination*. **PLoS ONE**, 20(4): e0321319. | https://doi.org/10.1371/journal.pone.0321319 |
| **[03]** | 🌐 OA | `03_Rohr_2025_Benefit_FMG_EMG_Fusion_Cross_Subject.pdf` | M. Rohr, J. Haidamous, N. Schäfer, S. Schaumann, B. Latsch, M. Kupnik, C. Hoog Antink (2025). *On the Benefit of FMG and EMG Sensor Fusion for Gesture Recognition Using Cross-Subject Validation*. **IEEE TNSRE**, 33, 935–944. | https://doi.org/10.1109/TNSRE.2025.3543649 |
| **[04]** | 🌐 OA | `04_Zhang_2026_Advances_EMG_Armbands_Multimodal_Fusion_iScience.pdf` | R. Zhang, Y. Hong, H. Dong, X. Yang, H. Zhang, L. Dang (2026). *Advances in electromyography armbands for gesture recognition and multimodal fusion*. **iScience**, 29(1), 114517. | https://pmc.ncbi.nlm.nih.gov/articles/PMC12818089/ |
| **[05]** | ✅ 4.3 MB | [`05_Rehman_2023_Assessment_Low_Density_FMG_Armband.pdf`](./papers/05_Rehman_2023_Assessment_Low_Density_FMG_Armband.pdf) | M. U. Rehman, K. Shah, I. U. Haq, S. Iqbal, M. A. Ismail, F. Selimefendigil (2023). *Assessment of Low-Density Force Myography Armband for Classification of Upper Limb Gestures*. **Sensors**, 23(5), 2716. | https://doi.org/10.3390/s23052716 |
| **[06]** | ✅ 6.2 MB | [`06_Rehman_2023_Wearable_FMG_Armband_Upper_Limb.pdf`](./papers/06_Rehman_2023_Wearable_FMG_Armband_Upper_Limb.pdf) | M. U. Rehman, K. Shah, I. U. Haq, S. Iqbal, M. A. Ismail (2023). *A Wearable Force Myography-Based Armband for Recognition of Upper Limb Gestures*. **Sensors**, 23(23), 9357. | https://doi.org/10.3390/s23239357 |
| **[07]** | ✅ 25.5 MB | [`07_MontanezBecerra_2026_MyoProBand_Modular_sEMG_Contextual.pdf`](./papers/07_MontanezBecerra_2026_MyoProBand_Modular_sEMG_Contextual.pdf) | A. M. Montañez-Becerra, D. Escobar-Saltarén, M. B. Salazar-Sánchez, F. A. Castaño-Usuga, S. C. Henao (2026). *MyoProBand: A Modular Multimodal Wearable for Forearm sEMG and Contextual Sensing*. **Sensors**, 26(22), 7184. | https://doi.org/10.3390/s26227184 |
| **[08]** | ✅ 3.8 MB | [`08_Carminati_2026_Why_Personalization_Matters_EMG_IMU_HRI.pdf`](./papers/08_Carminati_2026_Why_Personalization_Matters_EMG_IMU_HRI.pdf) | R. R. C. de Faria Carminati, G. Braglia, L. Biagiotti, R. F. Rohrich, A. S. de Oliveira, M. N. Hartmann, A. E. Lazzaretti (2026). *Why Personalization Matters: Cross-Subject Challenges in EMG-IMU-based HRI Activity Recognition*. **arXiv:2608.21620**. | https://arxiv.org/abs/2608.21620 |
| **[09]** | ✅ 1.7 MB | [`09_Lorenzini_Ajoudani_2023_Ergonomic_HRC_Industry_Review.pdf`](./papers/09_Lorenzini_Ajoudani_2023_Ergonomic_HRC_Industry_Review.pdf) | M. Lorenzini, M. Lagomarsino, L. Fortini, S. Gholami, A. Ajoudani (2023). *Ergonomic human-robot collaboration in industry: A review*. **Frontiers in Robotics and AI**, 9, 813907. | https://doi.org/10.3389/frobt.2022.813907 |
| **[10]** | 🌐 OA | `10_Tao_2018_Worker_Activity_Recognition_IMU_sEMG_CNN.pdf` | W. Tao, Z.-H. Lai, M. C. Leu, Z. Yin (2018). *Worker Activity Recognition in Smart Manufacturing Using IMU and sEMG Signals with Convolutional Neural Networks*. **Procedia Manufacturing**, 26, 1159–1166. | https://doi.org/10.1016/j.promfg.2018.07.152 |
| **[11]** | 🌐 OA | `11_AlAmin_2019_Action_Recognition_Assembly_Multimodal.pdf` | M. Al-Amin, W. Tao, D. Doell, R. Lingard, Z. Yin, M. C. Leu, R. Qin (2019). *Action Recognition in Manufacturing Assembly using Multimodal Sensor Fusion*. **Procedia Manufacturing**, 39, 158–167. | https://doi.org/10.1016/j.promfg.2020.01.288 |
| **[12]** | ✅ 19.3 MB | [`12_Kaifosh_Reardon_2025_Generic_Neuromotor_Interface_Nature.pdf`](./papers/12_Kaifosh_Reardon_2025_Generic_Neuromotor_Interface_Nature.pdf) | CTRL-labs at Reality Labs, P. Kaifosh, T. R. Reardon et al. (2025). *A generic non-invasive neuromotor interface for human-computer interaction*. **Nature**, 645. | https://doi.org/10.1038/s41586-025-09255-w |
| **[13]** | 🔒 유료 | `13_Fang_2025_Hybrid_sEMG_FMG_Muscle_Fatigue_Cascade_Fuzzy_Forest.pdf` | Y. Fang, L. Wu, X. Yu, Y. Peng, Y. Wang, Z. Ju (2025). *A Hybrid sEMG-FMG Sensor Fusion Approach Under Muscle Fatigue Using Cascade Fuzzy Forest*. **IEEE Trans. Fuzzy Systems**, 33(8), 2425–2434. | https://doi.org/10.1109/TFUZZ.2024.3505260 |
| **[14]** | 🔒 유료 | `14_Zou_2025_iFEMG_Integrated_Iontronic_FMG_sEMG_Force.pdf` | P. Zou, J. Wang, X. Zhao, X. Zhang, K. Hua, Y. Zha, R. Li, Y. Fan (2025). *Integrated Iontronic FMG-sEMG Sensing for Decoding Muscle Activation Mechanisms and Force Assessment*. **Advanced Healthcare Materials**, 14(16), e2500843. | https://doi.org/10.1002/adhm.202500843 |
| **[15]** | ✅ 2.6 MB | [`15_Lee_2026_PI_EMG_Privileged_Information.pdf`](./papers/15_Lee_2026_PI_EMG_Privileged_Information.pdf) | H. Y. Lee, N. Hadidi, E. Feghhi, M. Yuan, J. C. Kao (2026). *PI-EMG: Enhancing Surface Electromyographic Decoding using Privileged Information*. **arXiv:2612.26306**. | https://arxiv.org/abs/2612.26306 |
| **[16]** | ✅ 15.6 MB | [`16_Xiao_2025_Wrist2Finger_Fingertip_Force_UIST.pdf`](./papers/16_Xiao_2025_Wrist2Finger_Fingertip_Force_UIST.pdf) | Y. Xiao, Z. Huang, J. Ren, Y. Bai, H. Song, Z. Jin, Y. Gao (2025). *Wrist2Finger: Sensing Fingertip Force for Force-Aware Hand Interaction with a Ring-Watch Wearable*. **ACM UIST 2025** (arXiv:2510.04122). | https://arxiv.org/abs/2510.04122 |
| **[17]** | ✅ 1.5 MB | [`17_Mahmoodi_2025_EchoForce_Continuous_Grip_Force_ISWC.pdf`](./papers/17_Mahmoodi_2025_EchoForce_Continuous_Grip_Force_ISWC.pdf) | K. Mahmoodi, Y. Xie, T. Gemicioglu, C.-J. Lee, J. Kim, C. Zhang (2025). *EchoForce: Continuous Grip Force Estimation from Skin Deformation Using Active Acoustic Sensing on a Wristband*. **ACM ISWC 2025** (arXiv:2507.20437). | https://arxiv.org/abs/2507.20437 |
| **[18]** | ✅ 3.2 MB | [`18_Zhong_2026_ViMoWear_Visual_Motion_Guided_sEMG_IMU.pdf`](./papers/18_Zhong_2026_ViMoWear_Visual_Motion_Guided_sEMG_IMU.pdf) | W. Zhong, C. Ma, K. Nazarpour (2026). *ViMoWear: Visual Motion-Guided sEMG-IMU Representation Learning for Subject-Independent Thumb Gesture Recognition*. **arXiv:2609.27595**. | https://arxiv.org/abs/2609.27595 |
| **[19]** | ✅ 4.9 MB | [`19_DelPreto_2022_ActionSense_MIT_CSAIL_NeurIPS.pdf`](./papers/19_DelPreto_2022_ActionSense_MIT_CSAIL_NeurIPS.pdf) | J. DelPreto, C. Liu, Y. Luo, M. Foshey, Y. Li, A. Torralba, W. Matusik, D. Rus (2022). *ActionSense: A Multimodal Dataset and Recording Framework for Human Activities Using Wearable Sensors in a Kitchen Environment*. **NeurIPS 2022**. | https://action-sense.csail.mit.edu |
| **[20]** | ✅ 4.0 MB | [`20_Salter_2024_emg2pose_Hand_Pose_Benchmark_NeurIPS.pdf`](./papers/20_Salter_2024_emg2pose_Hand_Pose_Benchmark_NeurIPS.pdf) | S. Salter, R. Warren, C. Schlager, A. Spurr, S. Han, R. Bhasin, Y. Cai et al. (2024). *emg2pose: A Large and Diverse Benchmark for Surface Electromyographic Hand Pose Estimation*. **NeurIPS 2024** (arXiv:2412.02725). | https://arxiv.org/abs/2412.02725 |
| **[21]** | ✅ 19.6 MB | [`21_Xi_2026_EgoEMG_Bilateral_EMG_Vision_Hand_Pose.pdf`](./papers/21_Xi_2026_EgoEMG_Bilateral_EMG_Vision_Hand_Pose.pdf) | Z. Xi, J. Yu, Y. Duan, Y. Wang, J. Yu, Z. Xu, J. Feng, J. Zhou (2026). *EgoEMG: A Multimodal Egocentric Dataset with Bilateral EMG and Vision for Hand Pose Estimation*. **arXiv:2605.05712**. | https://arxiv.org/abs/2605.05712 |
| **[22]** | ✅ 2.5 MB | [`22_Connan_Castellini_2016_Wearable_FMG_EMG_Myocontrol.pdf`](./papers/22_Connan_Castellini_2016_Wearable_FMG_EMG_Myocontrol.pdf) | M. Connan, E. Ruiz Ramírez, B. Vodermayer, C. Castellini (2016). *Assessment of a Wearable Force- and Electromyography Device and Comparison of the Related Signals for Myocontrol*. **Frontiers in Neurorobotics**, 10, 17. | https://doi.org/10.3389/fnbot.2016.00017 |
| **[23]** | 🔒 유료 | `23_Castellini_Ravindra_2014_FSR_Single_Finger_Forces_BioRob.pdf` | C. Castellini, V. Ravindra (2014). *A wearable low-cost device based upon Force-Sensing Resistors to detect single-finger forces*. **IEEE BioRob 2014**, pp. 199–203. | https://doi.org/10.1109/BIOROB.2014.6913776 |
| **[24]** | ✅ 11.2 MB | [`24_Guo_2024_SpGesture_SFDA_sEMG_NeurIPS.pdf`](./papers/24_Guo_2024_SpGesture_SFDA_sEMG_NeurIPS.pdf) | W. Guo, Y. Sun, Y. Xu, Z. Qiao, Y. Yang, H. Xiong (2024). *SpGesture: Source-Free Domain-adaptive sEMG-based Gesture Recognition with Jaccard Attentive Spiking Neural Network*. **NeurIPS 2024** (arXiv:2405.14398). | https://arxiv.org/abs/2405.14398 |
| **[25]** | 🔒 유료 | `25_Zhang_2024_Reliable_SFDA_Cross_User_Myoelectric.pdf` | X. Zhang, L. Wu, X. Zhang, X. Chen, C. Li, X. Chen (2024). *Reliable Source-Free Domain Adaptation for Cross-User Myoelectric Pattern Recognition*. **IEEE Sensors Journal**, 24(23), 39363–39372. | https://doi.org/10.1109/JSEN.2024.3475818 |
