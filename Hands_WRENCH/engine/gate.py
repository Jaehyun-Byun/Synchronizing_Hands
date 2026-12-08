"""1차 물리 문턱: RF 보다 먼저, "렌치일 수가 없는" 순간을 걸러낸다 (0.05 ms).

  쥐었나  : 손끝 최대 ≥ 0.15  또는  팔뚝 FMG 평균 ≥ 0.2  또는  EMG ≥ 0.2
            (엄지로만 미는 파지는 손끝 하나만 눌리므로 N_tip ≥ 2 대신 '가장 센 손끝'을 쓴다)
  돌렸나  : 누적각 ≥ 25°  그리고  한 축 비율 ≥ 0.6  그리고  주축 회전 ≥ 12 °/s
  (v3) 쥔 채로 돌렸나 : 손끝/팔뚝 압력이 있는 순간에 돈 각도 ≥ 25°
            → 손을 뻗으며 돌린 뒤에 쥐는 동작(판 옮기기·잡고 버티기·누르기)은 렌치가 아니다
  (v3) 왕복하나 : 1.5초 안에 방향 전환 ≥ 1 (라쳇은 왕복, 스패너·육각렌치는 공중에서 되돌아온다)
            → 한 번 휙 돌리고 끝나는 동작(책장 넘기기·판 기울이기)을 거른다
  (v3) 축을 돌리나 : 회전 반경을 믿을 만한데(일치도 ≥ 0.3) 4.5 cm 미만이면 거절
            → 드라이버·뚜껑·문고리처럼 손이 제자리에서 비트는 동작
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from ..config import PhysicsGateConfig


@dataclass(frozen=True)
class GateDecision:
    passed: bool
    grip_ok: bool
    motion_ok: bool
    reason: str


def evaluate_physics_gate(
    feats: Mapping[str, float],
    cfg: PhysicsGateConfig | None = None,
) -> GateDecision:
    cfg = cfg or PhysicsGateConfig()
    if not cfg.enabled:
        return GateDecision(True, True, True, "GATE_OFF")

    fsr_max = float(feats.get("fsr_max", 0.0))
    fmg_mean = float(feats.get("fmg_mean", 0.0))
    emg_peak = max(float(feats.get("emg1_rms", 0.0)), float(feats.get("emg2_rms", 0.0)))

    theta_deg = float(feats.get("theta_deg", 0.0))
    r_uni = float(feats.get("r_uni", 0.0))
    gyro_dom_rms = float(feats.get("gyro_dom_rms", 0.0))

    grip_ok = (
        (fsr_max >= cfg.min_fsr_max)
        or (fmg_mean >= cfg.min_fmg_mean)
        or (emg_peak >= cfg.min_emg_rms)
    )
    motion_ok = (
        (theta_deg >= cfg.min_theta_deg)
        and (r_uni >= cfg.min_uniaxiality)
        and (gyro_dom_rms >= cfg.min_gyro_dom_rms_dps)
    )

    lever_cm = feats.get("lever_cm")
    spin_in_place = (
        cfg.min_lever_cm > 0.0
        and lever_cm is not None
        and float(feats.get("lever_fit", 0.0)) >= cfg.lever_trust_fit
        and float(feats.get("gyro_dom_rms", 0.0)) > 0.0
        and float(lever_cm) < cfg.min_lever_cm
        and float(lever_cm) > 0.0
    )

    if grip_ok and motion_ok and cfg.min_theta_grip_deg > 0.0 and "theta_grip" in feats \
            and float(feats["theta_grip"]) < cfg.min_theta_grip_deg:
        return GateDecision(False, True, False, f"REJECT_NOT_TURNED_WHILE_GRIPPING (θ_grip={float(feats['theta_grip']):.0f}°)")
    if grip_ok and motion_ok and cfg.min_reversals > 0 and float(feats.get("zc_omega", 0.0)) < cfg.min_reversals:
        return GateDecision(False, True, False, "REJECT_SINGLE_SWING (방향 전환 없음)")
    if grip_ok and motion_ok and spin_in_place:
        return GateDecision(False, True, False, f"REJECT_SPIN_IN_PLACE (lever={float(lever_cm):.1f}cm)")
    if grip_ok and motion_ok:
        return GateDecision(True, True, True, "PASS (grip_ok & uniaxial_motion_ok)")
    if not grip_ok and not motion_ok:
        return GateDecision(False, False, False, "REJECT_IDLE (no_grip & no_uniaxial_rotation)")
    if not grip_ok:
        return GateDecision(False, False, True, "REJECT_NO_GRIP (empty_hand_motion)")
    if theta_deg < cfg.min_theta_deg or gyro_dom_rms < cfg.min_gyro_dom_rms_dps:
        return GateDecision(False, True, False, f"REJECT_STATIC (theta={theta_deg:.1f}deg)")
    return GateDecision(False, True, False, f"REJECT_NON_UNIAXIAL (r_uni={r_uni:.2f})")
