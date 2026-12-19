"""프리셋: 같은 엔진에 설정 묶음만 바꿔 끼운다.

  v2  지금까지 쓰던 그대로 (비교 기준)
  v3  물리 결함을 고친 판 (기본값)
      ① 중력이 섞인 acc_dyn_rms·gar 대신, 중력을 뺀 순수 가속도와 "회전 반경"을 쓴다
         → 제자리 비틀기(드라이버·뚜껑·책장 넘기기)와 축을 돌리는 렌치를 물리적으로 구분
      ② 물리 문턱 추가: 쥔 채로 25° 이상 돌았나 · 1.5초 안에 방향 전환이 있나 · 회전 반경 4.5 cm 이상인가
         (손을 뻗으며 돌린 뒤 쥐는 동작, 한 번 휙 돌리는 동작, 제자리 비틀기를 거른다)
      ③ 켜기를 0.5초 연속(5프레임)으로: 오탐 7 → 4회/10분, 지연 +0.2초 (sim/tune.py 격자 탐색 결과)
      ④ Wi-Fi 로 패킷이 0.2초 이하 빠지면 직선으로 메우고, 더 길면 창을 비웠다가 다시 채운다
      ⑤ 학습 라벨 보호: 키를 누른 뒤 1.5초(긴 창 길이)와 블록 끝 0.5초는 학습에서 뺀다
         (창 안에 이전 동작이 남아 있거나, 키를 늦게 뗀 구간이라 라벨이 틀린다)

모델 파일(.pkl)에는 프리셋 이름과 특징 이름 목록이 같이 저장되므로 실시간 판단은 그 목록대로 돈다.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Dict, Tuple

from ..config import (
    DEMO_CLASSES,
    FEATURE_NAMES,
    FEATURE_NAMES_DEMO7,
    FEATURE_NAMES_V3,
    HysteresisConfig,
    KinematicsConfig,
    ModelConfig,
    PhysicsGateConfig,
    SamplingConfig,
    WrenchConfig,
)


@dataclass(frozen=True)
class Preset:
    name: str
    summary: str
    config: WrenchConfig
    features: Tuple[str, ...]
    label_guard_s: float = 0.0        # 라벨이 바뀐 뒤 학습에서 뺄 시간
    label_tail_s: float = 0.0         # 라벨 블록 끝에서 뺄 시간

    @property
    def classes(self) -> Tuple[str, ...]:
        return self.config.model.classes

    def guard_frames(self) -> Tuple[int, int]:
        hz = self.config.sampling.infer_hz
        return int(round(self.label_guard_s * hz)), int(round(self.label_tail_s * hz))

    def with_config(self, cfg: WrenchConfig) -> "Preset":
        return replace(self, config=cfg)


V2 = Preset(
    name="v2",
    summary="기존 엔진 그대로 (0.25 s + 1.5 s, 25특징, 물리 문턱, EMA+슈미트)",
    config=WrenchConfig(),
    features=FEATURE_NAMES,
)

V3 = Preset(
    name="v3",
    summary="v2 + 중력 보정·회전 반경·끊김 처리·라벨 보호",
    config=WrenchConfig(
        sampling=SamplingConfig(max_fill_packets=10),
        kinematics=KinematicsConfig(extended=True),
        gate=PhysicsGateConfig(min_lever_cm=4.5, min_theta_grip_deg=25.0, min_reversals=1),
        hysteresis=HysteresisConfig(enter_frames=5),
    ),
    features=FEATURE_NAMES_V3,
    label_guard_s=1.5,
    label_tail_s=0.5,
)

DEMO7 = Preset(
    name="demo7",
    summary="실제 암밴드 7채널(EMG2·FSR4·IMU1) 시연용 7동작 다중 분류 (드라이버·받히기·누르기·0/1/5·대기)",
    config=WrenchConfig(
        sampling=SamplingConfig(long_window_s=0.80, max_fill_packets=10),
        kinematics=KinematicsConfig(extended=True),
        gate=PhysicsGateConfig(enabled=False),
        hysteresis=HysteresisConfig(ema_alpha=0.55, enter_prob=0.45, enter_frames=3, exit_prob=0.30, exit_frames=3),
        model=ModelConfig(n_estimators=160, max_depth=14, min_samples_leaf=2, guard_frames=8, classes=DEMO_CLASSES),
    ),
    features=FEATURE_NAMES_DEMO7,
    label_guard_s=0.8,
    label_tail_s=0.3,
)

PRESETS: Dict[str, Preset] = {"v2": V2, "v3": V3, "demo7": DEMO7}
DEFAULT_PRESET = "v3"


def get(name: str = DEFAULT_PRESET) -> Preset:
    if name not in PRESETS:
        raise KeyError(f"프리셋 '{name}' 없음. 가능한 값: {', '.join(PRESETS)}")
    return PRESETS[name]
