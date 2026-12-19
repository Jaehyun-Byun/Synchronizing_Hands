"""모든 숫자를 한곳에: 창 길이, 필터, 문턱, 학습 설정, 안정화, 네트워크.

숫자를 바꾸려면 여기(또는 engine/presets.py 의 프리셋)만 고친다.
같은 값이 오프라인 테스트, 시뮬레이터 검증, 실시간 판단에 똑같이 쓰인다.

판단 순서 (engine/recognizer.py)
  패킷 → EMG 필터 → 두 창 특징(짧은 창: 쥐었나 / 긴 창: 돌렸나) → 물리 문턱 → Random Forest → 안정화 → 화면
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Tuple


@dataclass(frozen=True)
class SamplingConfig:
    """센서 속도와 두 창의 길이."""

    emg_hz: float = 1000.0          # 팔뚝 EMG 2ch
    slow_hz: float = 100.0          # FMG 4ch · 손끝 FSR 4ch · IMU 6축
    packet_hz: float = 50.0         # 'W1' 패킷 (EMG 20샘플 + 느린 프레임 2개)
    infer_hz: float = 10.0          # 판단 횟수 (패킷 5개마다)
    short_window_s: float = 0.25    # 짧은 창: 지금 쥐고 있나 (피그마 v1 = 0.2)
    long_window_s: float = 1.50     # 긴 창: 돌리고 있나 (피그마 v1 = 1.0)
    max_fill_packets: int = 0       # 이만큼 이하로 빠진 패킷은 직선으로 메운다. 더 길게 끊기면 창을 비운다.
                                    # 0 = 순번(seq)을 보지 않음 (v2 원래 동작: 끊긴 데를 그냥 이어 붙임)

    @property
    def emg_short_samples(self) -> int:
        return int(round(self.emg_hz * self.short_window_s))

    @property
    def slow_short_samples(self) -> int:
        return int(round(self.slow_hz * self.short_window_s))

    @property
    def slow_long_samples(self) -> int:
        return int(round(self.slow_hz * self.long_window_s))

    @property
    def packets_per_infer(self) -> int:
        return max(1, int(round(self.packet_hz / self.infer_hz)))


@dataclass(frozen=True)
class EmgFilterConfig:
    """EMG 원신호 다듬기 (SENIAM 권장 대역)."""

    highpass_hz: float = 20.0       # 피부·전선 흔들림 제거
    lowpass_hz: float = 450.0       # 500 Hz(나이퀴스트) 아래
    notch_hz: float = 60.0          # 한국 전원 험
    notch_q: float = 20.0           # 좁게 (근육 신호는 살린다)


@dataclass(frozen=True)
class KinematicsConfig:
    """긴 창 회전 특징."""

    min_gyro_rms_dps: float = 10.0               # 이보다 조용하면 E_rot = 0
    rot_band_hz: Tuple[float, float] = (0.33, 3.0)
    total_band_hz: Tuple[float, float] = (0.33, 15.0)
    zc_deadband_dps: float = 15.0                # 방향 전환을 셀 때 무시할 작은 흔들림
    gar_accel_eps_g: float = 0.05
    # v3 전용: 가속도로 "손이 축에서 얼마나 떨어져 도는가(회전 반경)"를 잰다
    extended: bool = False                       # True 면 lin_acc_rms · gar_lin · lever_cm · lever_fit 도 계산
    lever_min_gyro_dps: float = 25.0             # 이보다 덜 돌면 반경을 재지 않는다 (0 으로 둔다)
    lever_smooth_hz: float = 4.0                 # 손 흔들림·떨림을 덜어내는 저역 통과 (스트로크는 0.4~1.2 Hz)


@dataclass(frozen=True)
class GripConfig:
    """짧은 창 파지 특징."""

    active_tip_threshold: float = 0.15   # 손끝이 "눌렸다"고 보는 정규화 값 (N_tip)
    norm_clip_max: float = 1.50          # 정규화 값 상한
    min_emg_span: float = 20.0           # 보정 폭이 너무 작을 때 나눗셈 폭발 방지
    min_force_span: float = 35.0
    grip_fmg_on: float = 0.35            # v3 θ_grip: 손끝이 안 눌려도 팔뚝 압력이 이만큼이면 '쥐고 있다'로 본다


@dataclass(frozen=True)
class PhysicsGateConfig:
    """RF 앞의 1차 물리 문턱: (쥐고 있다) AND (한 축으로 충분히 돌았다)."""

    enabled: bool = True
    min_fsr_max: float = 0.15
    min_fmg_mean: float = 0.20
    min_emg_rms: float = 0.20
    min_theta_deg: float = 25.0
    min_uniaxiality: float = 0.60
    min_gyro_dom_rms_dps: float = 12.0
    min_lever_cm: float = 0.0            # v3: 반경을 잴 수 있을 때 이보다 작으면 거절 (드라이버·손목 비틀기). 0 = 끔
    lever_trust_fit: float = 0.30        # 회전 반경 값을 믿는 최소 일치도 (작고 느린 동작은 반경을 못 재므로 거절하지 않는다)
    min_theta_grip_deg: float = 0.0      # v3: '쥔 채로' 돈 각도. 손을 뻗으며 돌린 뒤에 쥐는 동작을 거른다. 0 = 끔
    min_reversals: int = 0               # v3: 1.5초 안에 방향 전환 최소 횟수 (한 번 휙 돌리고 끝나는 동작을 거른다). 0 = 끔


@dataclass(frozen=True)
class HysteresisConfig:
    """확률을 화면 상태로 바꾸는 안정화 (켜기는 엄하게, 끄기는 느긋하게)."""

    ema_alpha: float = 0.60              # p_부드럽게 = 0.6·p_RF + 0.4·이전 값
    enter_prob: float = 0.65             # 켜기: 0.65 이상이
    enter_frames: int = 3                #       3번 연속 (0.3초)
    exit_prob: float = 0.35              # 끄기: 0.35 미만이
    exit_frames: int = 5                 #       5번 연속 (0.5초) → 재파지 틈은 버틴다
    fast_release_frames: int = 4         # 손을 완전히 놓고 가만히 있으면 0.4초 만에 끈다
    fast_release_fsr_max: float = 0.08
    fast_release_fmg_mean: float = 0.12
    fast_release_gyro_dps: float = 10.0


@dataclass(frozen=True)
class ModelConfig:
    """Random Forest."""

    n_estimators: int = 100
    max_depth: int = 10
    min_samples_leaf: int = 3
    random_state: int = 42
    test_ratio: float = 0.30
    guard_frames: int = 15
    classes: Tuple[str, ...] = ("IDLE", "WRENCH", "GRIP_STILL", "WAVE_EMPTY", "OTHER_TOOL")


@dataclass(frozen=True)
class NetworkConfig:
    find_port: int = 6002                # Pico가 PC를 찾을 때 ("SH?" → "SH!")
    sensor_port: int = 6100              # 숙련자 Pico → PC ('W1' 146 B, 50 Hz)
    result_port: int = 6101              # PC → 보조자 Pico ('WR' 10 B, 10 Hz)
    stale_ms: int = 500                  # 센서 패킷이 이만큼 안 오면 "신호 끊김" (화면은 회색)


@dataclass(frozen=True)
class WrenchConfig:
    sampling: SamplingConfig = field(default_factory=SamplingConfig)
    emg_filter: EmgFilterConfig = field(default_factory=EmgFilterConfig)
    kinematics: KinematicsConfig = field(default_factory=KinematicsConfig)
    grip: GripConfig = field(default_factory=GripConfig)
    gate: PhysicsGateConfig = field(default_factory=PhysicsGateConfig)
    hysteresis: HysteresisConfig = field(default_factory=HysteresisConfig)
    model: ModelConfig = field(default_factory=ModelConfig)
    network: NetworkConfig = field(default_factory=NetworkConfig)

    def to_dict(self) -> dict:
        return asdict(self)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")


# v2 특징 25개 (순서 고정. 학습된 모델 파일에 이름 목록이 같이 저장된다)
FEATURE_NAMES: Tuple[str, ...] = (
    # 짧은 창 0.25 s: 쥐었나 (17)
    "tip_T", "tip_I", "tip_M", "tip_P",          # 손끝 FSR 4개 (정규화)
    "fsr_max",                                   # 가장 세게 눌린 손끝 (엄지 밀기도 잡힌다)
    "n_tip",                                     # 눌린 손끝 수 (> 0.15)
    "c_tip",                                     # 집중도 = 최대 / 합
    "fmg_mean", "fmg_max", "fmg_std",            # 팔뚝 FMG 4ch
    "emg1_rms", "emg2_rms", "emg1_mav", "emg2_mav", "emg_wl",
    "emg_ratio",                                 # 굽힘근 비율
    "emg_cci",                                   # 동시 수축 지수
    # 긴 창 1.5 s: 돌렸나 (8)
    "gyro_rms",                                  # 3축 합성 [°/s]
    "gyro_dom_rms",                              # 주 회전축 [°/s]
    "r_uni",                                     # 한 축 회전 비율 λ1/Σλ
    "theta_deg",                                 # 주축 누적 회전각 [°]
    "e_rot",                                     # 0.33~3 Hz 회전 에너지 비율
    "zc_omega",                                  # 방향 전환 횟수
    "acc_dyn_rms",                               # 평균 뺀 가속도 RMS [g] (주의: 손이 기울면 중력 변화가 섞인다)
    "gar",                                       # gyro_dom_rms / (acc_dyn_rms + 0.05)
)

# v3 특징 27개: v2 에서 중력이 섞인 두 개(acc_dyn_rms, gar)를 빼고 물리적으로 맞는 4개를 넣었다
V3_MOTION_EXTRA: Tuple[str, ...] = (
    "lin_acc_rms",                               # 중력 뺀 순수 가속도 RMS [g]
    "gar_lin",                                   # gyro_dom_rms / (lin_acc_rms + 0.05)
    "theta_grip",                                # 쥔 채로 돈 각도 [°] (손끝 ≥ 0.15 또는 팔뚝 압력 ≥ 0.35 인 순간만 합산)
    "grip_frac",                                 # 긴 창 1.5초 중 쥐고 있던 비율
    "lever_cm",                                  # 회전 반경: 렌치 10~25, 육각렌치 7~12, 드라이버 2~4 cm
    "lever_fit",                                 # "한 축을 중심으로 도는 강체" 모델이 가속도를 설명하는 정도 0~1
)
FEATURE_NAMES_V3: Tuple[str, ...] = tuple(n for n in FEATURE_NAMES if n not in ("acc_dyn_rms", "gar")) + V3_MOTION_EXTRA

# 사람이 읽는 이름 (대시보드·리포트용)
FEATURE_LABELS = {
    "tip_T": "엄지 끝", "tip_I": "검지 끝", "tip_M": "중지 끝", "tip_P": "넷째 손끝",
    "fsr_max": "가장 센 손끝", "n_tip": "눌린 손끝 수", "c_tip": "손끝 집중도",
    "fmg_mean": "팔뚝 압력 평균", "fmg_max": "팔뚝 압력 최대", "fmg_std": "팔뚝 압력 퍼짐",
    "emg1_rms": "굽힘근 EMG", "emg2_rms": "폄근 EMG", "emg1_mav": "굽힘근 EMG(MAV)", "emg2_mav": "폄근 EMG(MAV)",
    "emg_wl": "EMG 파형 길이", "emg_ratio": "굽힘근 비율", "emg_cci": "동시 수축",
    "gyro_rms": "회전 세기(3축)", "gyro_dom_rms": "주축 회전 세기", "r_uni": "한 축 회전 비율",
    "theta_deg": "누적 회전각", "e_rot": "왕복 리듬 비율", "zc_omega": "방향 전환 횟수",
    "acc_dyn_rms": "가속도 변화(중력 포함)", "gar": "회전/가속 비(중력 포함)",
    "lin_acc_rms": "순수 가속도", "gar_lin": "회전/순수가속 비", "lever_cm": "회전 반경", "lever_fit": "한 축 공전 일치도",
    "theta_grip": "쥔 채로 돈 각도", "grip_frac": "쥐고 있던 비율",
}


# 녹화할 때 누르는 숫자 키 → (학습 라벨, 세부 라벨, 화면 이름). 웹 작업대와 step3 가 같은 표를 쓴다.
# 세부 라벨은 렌치 종류별 재현율을 따로 보려고 붙인다 (학습 클래스는 앞의 5개뿐).
RECORD_LABELS: Tuple[Tuple[str, str, str, str], ...] = (
    ("1", "IDLE", "idle_rest", "쉬기"),
    ("2", "WRENCH", "wrench_power_ratchet", "렌치: 손 전체로 왕복"),
    ("3", "WRENCH", "wrench_thumb_push", "렌치: 엄지로 밀기"),
    ("4", "WRENCH", "wrench_slow_spanner", "렌치: 한 방향 + 다시 잡기"),
    ("5", "WRENCH", "wrench_allen_key", "렌치: 육각렌치 (IKEA)"),
    ("6", "GRIP_STILL", "grip_static", "쥐고 가만히 · 누르기"),
    ("7", "WAVE_EMPTY", "wave_empty", "빈손 흔들기"),
    ("8", "OTHER_TOOL", "other_tool_impact", "다른 공구 (망치 · 드라이버)"),
    ("9", "OTHER_TOOL", "other_twist", "헷갈리는 비틀기 (뚜껑 · 판 옮기기)"),
)


# ── 시연용 7동작 암밴드 전용 특징(29D) & 라벨 (EMG 2 + FSR 4 + IMU 1) ──
FEATURE_NAMES_DEMO7: Tuple[str, ...] = (
    # 팔뚝 암밴드 FSR 4ch (11)
    "fmg1", "fmg2", "fmg3", "fmg4",
    "fmg1_rel", "fmg2_rel", "fmg3_rel", "fmg4_rel",
    "fmg_mean", "fmg_max", "fmg_std",
    # 팔뚝 EMG 2ch (8)
    "emg1_rms", "emg2_rms", "emg1_mav", "emg2_mav", "emg_wl",
    "emg_ratio", "emg_cci", "emg_diff",
    # 팔뚝 IMU 6축 자세 + 회전 (10)
    "grav_x", "grav_y", "grav_z",
    "short_gyro_rms",
    "gyro_rms", "gyro_dom_rms", "r_uni", "theta_deg", "e_rot", "zc_omega",
)

DEMO_CLASSES: Tuple[str, ...] = (
    "IDLE",
    "DRIVER",
    "SUPPORT_UP",
    "PRESS_DOWN",
    "HAND_0",
    "HAND_1",
    "HAND_5",
)

DEMO_RECORD_LABELS: Tuple[Tuple[str, str, str, str], ...] = (
    ("1", "IDLE",       "idle_rest",   "쉬기 · 대기"),
    ("2", "DRIVER",     "driver_turn", "드라이버 돌리기"),
    ("3", "SUPPORT_UP", "support_up",  "아래에서 받히기"),
    ("4", "PRESS_DOWN", "press_down",  "힘주며 누르기"),
    ("5", "HAND_0",     "hand_0",      "주먹 쥐기 (0)"),
    ("6", "HAND_1",     "hand_1",      "손가락 하나 (1)"),
    ("7", "HAND_5",     "hand_5",      "전부 피기 (5)"),
)

FEATURE_LABELS.update({
    "fmg1": "FSR1 (45°)", "fmg2": "FSR2 (135°)", "fmg3": "FSR3 (225°)", "fmg4": "FSR4 (315°)",
    "fmg1_rel": "FSR1 비율", "fmg2_rel": "FSR2 비율", "fmg3_rel": "FSR3 비율", "fmg4_rel": "FSR4 비율",
    "emg_diff": "굽힘−폄 차이",
    "grav_x": "자세 중력 X", "grav_y": "자세 중력 Y", "grav_z": "자세 중력 Z",
    "short_gyro_rms": "순간 회전속도",
})
