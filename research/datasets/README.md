# Synchronizing Hands — 공개 데이터셋 & 레퍼런스 코드 저장소 (`D01`–`D10`)

이 폴더는 **Synchronizing Hands**의 5대 연구 트랙(공구·협업 인식, 근피로, 특권 정보 기반 손끝 압력/포즈 추정, 재착용·자세 보정, 엣지 하드웨어)에 직접 활용할 수 있도록 **검증 완료된 공개 데이터셋과 동반 오픈소스 10종(총 10,261개 파일 · 약 1.60 GB)**을 정리해 둔 곳입니다.

* 연계 로드맵 및 논문 원문: [`../research_roadmap.md`](../research_roadmap.md) · [`../papers/`](../papers/)
* 초대용량 원본(Zenodo 567 MB ~ 8.7 GB) 추가 다운로드 도구: [`./download_large_datasets.py`](./download_large_datasets.py)

---

## 1. 로컬 다운로드 완료 목록 (`D01`–`D10`)

| ID | 폴더 | 상태 / 용량 | 연관 논문 | 센서 모달리티 & 핵심 내용 | 적합한 트랙 |
| :---: | :--- | :---: | :---: | :--- | :---: |
| **D01** | [`D01_MAGIC_HRI_EMG_IMU/`](./D01_MAGIC_HRI_EMG_IMU/) | ✅ 전체<br>**184.4 MB** (5,833파일) | `[08]` | **Myo 8ch sEMG + IMU** (11명, 53동작: **렌치·드라이버·전동드라이버·핸드오버·조립**) | 트랙 C · D |
| **D02** | [`D02_FMG_HRI_Applied_Forces/`](./D02_FMG_HRI_Applied_Forces/) | ✅ 전체<br>**45.7 MB** (346 CSV) | - | **전완 FSR FMG (16/32ch) + 1D/2D/3D 실제 손 작용력(Applied Force)** (Zenodo `6632020`) | **트랙 A** · B |
| **D03** | [`D03_MyoProBand_1kHz_sEMG_Pressure_IMU/`](./D03_MyoProBand_1kHz_sEMG_Pressure_IMU/) | ✅ 전체<br>**269.7 MB** (23파일) | `[07]` | **1 kHz 전완 sEMG + 접촉 압력 + 피부 임피던스 + IMU + 분석 스크립트** (우리 ESP32와 동일한 **1 kHz**!) | 트랙 B · D · E |
| **D04** | [`D04_sEMG_MANUS_Finger_Joints/`](./D04_sEMG_MANUS_Finger_Joints/) | ⚡ 메타+코드<br>**1.3 MB** *(원본 567 MB 스크립트 지원)* | - | **8ch sEMG + 10ch IMU + 20ch MANUS 손가락 관절각 + 손목 쿼터니언** (`manifest.csv`, `CODEBOOK.md`, `sEMG-manus-manager`) | **트랙 A** |
| **D05** | [`D05_Finger_Force_FSR/`](./D05_Finger_Force_FSR/) | ✅ 전체<br>**13.1 MB** (`allFSR.csv`) | - | **개별 손가락 FSR 작용력(Finger Applied Force)** 시계열 데이터 (Figshare `25308472`) | **트랙 A** |
| **D06** | [`D06_LibEMG_3DCDataset_EMG_IMU/`](./D06_LibEMG_3DCDataset_EMG_IMU/) | ✅ 전체<br>**392.9 MB** (3,875파일) | - | **8ch 양극 sEMG + IMU** (22명, 11제스처 · `LibEMG` 표준 벤치마크) | 트랙 C · D |
| **D07** | [`D07_emg2pose_Mini_3D_HandPose/`](./D07_emg2pose_Mini_3D_HandPose/) | ✅ Mini 전체<br>**622.6 MB** (tar+csv) | `[20]` | **Meta Reality Labs 손목 16ch sEMG → 3D 손 관절 포즈** 공식 Mini 세트 + 전체 메타데이터 | **트랙 A** |
| **D08** | [`D08_sEMG_Muscle_Fatigue/`](./D08_sEMG_Muscle_Fatigue/) | ✅ 컴팩트 전체<br>**52.9 MB** *(+3.15 GB 원본 스크립트)* | - | ① **악력(Handgrip) sEMG 근피로 데이터 + STFT/CNN 코드** (`handgrip_fatigue_repo/`)<br>② **자가 근피로 지수(RPE) 라벨·프로토콜·주파수 분석 노트북 `code.ipynb`** (Zenodo `14182446`) | **트랙 B** |
| **D09** | [`D09_BEAR_Labs_EMG_FMG_Load_Posture/`](./D09_BEAR_Labs_EMG_FMG_Load_Posture/) | ⚡ 코드+스키마<br>**0.1 MB** *(원본 8.7 GB 스크립트 지원)* | `[02]` | **8ch FMG + 8ch sEMG** (27명 × 4파지 × **5하중 0~1000g** × **8팔자세**, 2 kHz · Zenodo `15420178`) | **트랙 A · B · D** |
| **D10** | [`D10_Companion_Code_Bracelet_Wrist2Finger/`](./D10_Companion_Code_Bracelet_Wrist2Finger/) | ✅ 전체<br>**20.6 MB** (64파일) | `[01]`, `[16]` | ① `ASM-FAU/Multimodal-Bracelet`: FMG+sEMG+IMU 브레이슬릿 3D CAD·회로·펌웨어<br>② `wood-3545/Wrist2Finger`: 손끝 힘·포즈 동시 추정 Dual-Branch Transformer 코드 | 트랙 A · E |

---

## 2. 대용량 원본(선택) 1클릭 추가 다운로드 방법

디스크 절약과 서버 속도 제한(Zenodo) 대응을 위해, 500 MB 이상 초대용량 Zenodo 단일 아카이브 3개는 **이어받기(`curl -C -`)가 지원되는 전용 스크립트**로 분리해 두었습니다. 필요한 것만 골라 실행하세요.

```powershell
# 목록 및 용량 확인
uv run python research/datasets/download_large_datasets.py --list

# D04: sEMG-MANUS 원본 zip (567 MB)
uv run python research/datasets/download_large_datasets.py --target D04

# D08: Zenodo 14182446 근피로 원시 sEMG zip (3.15 GB)
uv run python research/datasets/download_large_datasets.py --target D08_raw

# D09: BEAR-Labs 27명 EMG+FMG (자세×하중) 전체 Data.zip (8.70 GB)
uv run python research/datasets/download_large_datasets.py --target D09_raw
```

---

## 3. 포털 직접 접속형 초대형 외부 데이터셋 (`E01`–`E04`)

아래 4종은 수십~수백 GB이거나 포털 약관 동의 후 개별 피험자 단위로 받아야 하는 대표 공개 데이터셋입니다.

| ID | 데이터셋 | 연관 논문 | 규모 | 모달리티 | 공식 포털 링크 |
| :---: | :--- | :---: | :---: | :--- | :--- |
| **E01** | **GREFTUD (GREF Dataset)** | `[03]` | 13명 · 66동작 | 압전 FMG + sEMG (Cross-Subject) | https://tudatalib.ulb.tu-darmstadt.de/handle/tudatalib/4525 |
| **E02** | **MIT CSAIL ActionSense** | `[19]` | ~100 GB+ | **촉각 글러브(손끝 압력) + 전완 EMG + 17 IMU + 비전** | https://action-sense.csail.mit.edu/ |
| **E03** | **Ninapro DB2 / DB5 / DB7** | - | 피험자별 zip | sEMG + IMU + CyberGlove + **손가락 힘(DB2)** | https://ninapro.hevs.ch/ |
| **E04** | **Meta Generic sEMG (Nature 2025)** | `[12]` | 300명+ · 100h+ | 범용 손목 sEMG (연속/이산/필기) | https://doi.org/10.1038/s41586-025-09255-w |

---

## 4. 트랙별 바로 시작 추천 조합

* **트랙 A (암밴드 단독 손끝 압력·파지력 추정)** → `D02`(전완 FSR→힘) + `D05`(손끝 FSR) + `D07`(emg2pose 3D 포즈) + `D10/wood-3545_Wrist2Finger`
* **트랙 B (1 kHz sEMG × FMG 근피로)** → `D03`(1 kHz sEMG+압력+IMU) + `D08`(근피로 STFT/CNN + `code.ipynb`)
* **트랙 C (렌치·드라이버 공구 & 협업 인식)** → `D01`(MAGIC-HRI 렌치·드라이버·핸드오버) + `D06`(LibEMG 3DCDataset)
* **트랙 D (재착용 & 팔 자세 변화 강건화)** → `D01`(11명 Cross-Subject) + `D03`(접촉 압력·임피던스 변화) + `D09`(자세×하중 변화)
