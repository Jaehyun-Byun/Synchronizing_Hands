# [시뮬 비교 기준 · 고치지 말 것] 예전 Feature_1/Wrench/common/features.py (v1) 를 그대로 옮긴 사본.
#   원본 폴더는 _archive/Feature_1_Wrench_v1_1208 (2026-12-08 보관). sim/scoring.py 의 figma_v1 이 쓴다.
# Feature_1/Wrench 이중 슬라이딩 윈도우(0.2초 파지 + 1.0초 회전) 특징 추출 엔진
# - 외부 라이브러리 없이 순수 Python 표준 모듈(math, json)만으로 동작 -> Step 1~3 즉시 실행 가능
# - Figma '01 · 렌치돌리기' 수식 (1)~(3)과 1:1 대응
import json
import math
from collections import deque
from pathlib import Path

# 모델에 입력되는 21개 특징 이름 (순서 고정)
FEATURE_NAMES = [
    # --- 단기 0.2초 윈도우: 파지 & 근육 힘 (16개) ---
    "emg1_mav",     # 팔뚝 굽힘근 평균절대값 (정규화)
    "emg2_mav",     # 팔뚝 폄근 평균절대값 (정규화)
    "emg1_rms",     # 팔뚝 굽힘근 RMS (정규화)
    "emg2_rms",     # 팔뚝 폄근 RMS (정규화)
    "emg_wl",       # 근전도 파형 길이 WL (정규화)
    "emg_ratio",    # 굽힘/폄 비율 R_EMG
    "fmg_mean",     # 팔뚝 FMG 4ch 평균 (정규화)
    "fmg_max",      # 팔뚝 FMG 4ch 최대 (정규화)
    "fmg_std",      # 팔뚝 FMG 4ch 공간 편차
    "tip_T",        # 엄지 끝 FSR (정규화)
    "tip_I",        # 검지 끝 FSR (정규화)
    "tip_M",        # 중지 끝 FSR (정규화)
    "tip_P",        # 소지 끝 FSR (정규화)
    "n_tip",        # Eq.(1) 눌린 손가락 수 (f_i > 0.15)
    "c_tip",        # 손끝 압력 집중도 max / sum (렌치 다지파지 vs 나사 한손가락)
    "f_grip",       # Eq.(1) 종합 파지 힘 = 0.45*EMG_RMS + 0.35*FMG + 0.20*FSR
    # --- 장기 1.0초 윈도우: 손목 왕복 회전 리듬 & 회전량 (5개) ---
    "gyro_rms",     # 3축 자이로 합성 RMS [°/s]
    "gyro_dom_rms", # 주 회전축 자이로 RMS [°/s]
    "e_rot",        # Eq.(2) 0.5~3 Hz 대역 회전 에너지 비율 (0~1)
    "zc_omega",     # Eq.(2) 주축 방향 전환(부호 교차) 횟수 (노이즈 데드밴드 적용)
    "theta_deg",    # Eq.(3) 최근 1초간 주축 누적 회전 각도 [°]
]

DEFAULT_CALIB = {
    "emg_dc": [2048.0, 2048.0],          # EMG 무부하 중심 오프셋 (12비트 ADC 기준)
    "emg_rest": [15.0, 15.0],            # 휴식 시 EMG RMS 바닥값
    "emg_grip": [280.0, 220.0],          # 기준 악력 시 EMG RMS
    "fmg_rest": [20.0, 20.0, 20.0, 20.0],
    "fmg_grip": [450.0, 450.0, 450.0, 450.0],
    "tip_rest": [10.0, 10.0, 10.0, 10.0],
    "tip_grip": [500.0, 500.0, 500.0, 500.0],
    "gyro_bias": [0.0, 0.0, 0.0],        # 휴식 시 자이로 영점 오프셋 [°/s]
}

# 0.5 ~ 3.0 Hz 대역 DFT 계산용 사전 계수 (100Hz, 100샘플, 0.5Hz 간격: 0.5..3.0Hz 및 0.5..15Hz)
_N_LONG = 100
_TWO_PI = 2.0 * math.pi
_ROT_FREQS = (0.5, 1.0, 1.5, 2.0, 2.5, 3.0)
_ALL_FREQS = tuple(0.5 * k for k in range(1, 31))  # 0.5 ~ 15.0 Hz
_COS_SIN = {
    f: tuple((math.cos(_TWO_PI * f * n / 100.0), math.sin(_TWO_PI * f * n / 100.0)) for n in range(_N_LONG))
    for f in _ALL_FREQS
}


def load_calibration(path: Path) -> dict:
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        out = dict(DEFAULT_CALIB)
        out.update(data)
        return out
    return dict(DEFAULT_CALIB)


def save_calibration(path: Path, calib: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(calib, indent=2, ensure_ascii=False), encoding="utf-8")


def _norm(val: float, lo: float, hi: float) -> float:
    span = max(hi - lo, 25.0)
    return max(0.0, min(1.5, (val - lo) / span))


def _dft_power(series, freq: float) -> float:
    re = 0.0
    im = 0.0
    table = _COS_SIN[freq]
    for x, (c, s) in zip(series, table):
        re += x * c
        im -= x * s
    return re * re + im * im


def _count_zero_crossings(series, deadband_dps: float = 15.0) -> int:
    """실제 MPU-6050 정지 노이즈(±1~2°/s)에서 거짓 교차를 막기 위한 히스테리시스 부호 교차 횟수."""
    state = 0   # +1 (감기 방향), -1 (풀기 방향), 0 (아직 결정 안 됨)
    crossings = 0
    for v in series:
        if v >= deadband_dps:
            if state == -1:
                crossings += 1
            state = 1
        elif v <= -deadband_dps:
            if state == 1:
                crossings += 1
            state = -1
    return crossings


class DualWindowBuffer:
    """최근 1.0초(50패킷)를 유지하면서 0.2초(파지) + 1.0초(회전) 특징을 추출하는 버퍼."""

    def __init__(self, calib: dict | None = None):
        self.calib = dict(DEFAULT_CALIB)
        if calib:
            self.calib.update(calib)
        # 50Hz 패킷 기준: 10패킷 = 0.2초, 50패킷 = 1.0초
        self.emg1 = deque(maxlen=200)      # 최근 0.2초 (1kHz × 0.2s)
        self.emg2 = deque(maxlen=200)
        self.fmg = deque(maxlen=20)        # 최근 0.2초 (100Hz × 0.2s)
        self.tip = deque(maxlen=20)
        self.gyro = deque(maxlen=100)      # 최근 1.0초 (100Hz × 1.0s)
        self.acc = deque(maxlen=100)

    def push(self, emg1_20, emg2_20, slow_frames_2):
        self.emg1.extend(emg1_20)
        self.emg2.extend(emg2_20)
        bx, by, bz = self.calib["gyro_bias"]
        for fr in slow_frames_2:
            self.fmg.append(fr["fmg"])
            self.tip.append(fr["tip"])
            gx, gy, gz = fr["gyro_dps"]
            self.gyro.append((gx - bx, gy - by, gz - bz))
            self.acc.append(fr["acc_g"])

    @property
    def ready(self) -> bool:
        """1.0초(100프레임)가 꽉 찼는지 여부."""
        return len(self.gyro) >= _N_LONG and len(self.emg1) >= 200

    def extract(self) -> dict[str, float]:
        """현재 버퍼에서 21개 특징을 dict로 계산한다."""
        c = self.calib

        # ── 1. 단기 0.2초: EMG (1kHz, 200샘플) ──
        dc1, dc2 = c["emg_dc"]
        e1 = [v - dc1 for v in self.emg1]
        e2 = [v - dc2 for v in self.emg2]
        n_e = len(e1)

        raw_mav1 = sum(abs(v) for v in e1) / n_e
        raw_mav2 = sum(abs(v) for v in e2) / n_e
        raw_rms1 = math.sqrt(sum(v * v for v in e1) / n_e)
        raw_rms2 = math.sqrt(sum(v * v for v in e2) / n_e)
        raw_wl1 = sum(abs(e1[i] - e1[i - 1]) for i in range(1, n_e)) / n_e
        raw_wl2 = sum(abs(e2[i] - e2[i - 1]) for i in range(1, n_e)) / n_e

        emg1_mav = _norm(raw_mav1, c["emg_rest"][0] * 0.8, c["emg_grip"][0] * 0.8)
        emg2_mav = _norm(raw_mav2, c["emg_rest"][1] * 0.8, c["emg_grip"][1] * 0.8)
        emg1_rms = _norm(raw_rms1, c["emg_rest"][0], c["emg_grip"][0])
        emg2_rms = _norm(raw_rms2, c["emg_rest"][1], c["emg_grip"][1])
        emg_wl = 0.5 * (
            _norm(raw_wl1, c["emg_rest"][0] * 0.5, c["emg_grip"][0] * 0.8)
            + _norm(raw_wl2, c["emg_rest"][1] * 0.5, c["emg_grip"][1] * 0.8)
        )
        emg_ratio = emg1_rms / (emg1_rms + emg2_rms + 1e-6)

        # ── 2. 단기 0.2초: 팔뚝 FMG 4ch + 손끝 FSR 4ch (100Hz, 20프레임) ──
        n_s = len(self.fmg)
        fmg_ch = [
            _norm(sum(fr[ch] for fr in self.fmg) / n_s, c["fmg_rest"][ch], c["fmg_grip"][ch])
            for ch in range(4)
        ]
        fmg_mean = sum(fmg_ch) / 4.0
        fmg_max = max(fmg_ch)
        fmg_std = math.sqrt(sum((v - fmg_mean) ** 2 for v in fmg_ch) / 4.0)

        tip_ch = [
            _norm(sum(fr[ch] for fr in self.tip) / n_s, c["tip_rest"][ch], c["tip_grip"][ch])
            for ch in range(4)
        ]
        tip_sum = sum(tip_ch)
        n_tip = float(sum(1 for v in tip_ch if v > 0.15))
        c_tip = max(tip_ch) / (tip_sum + 1e-6) if tip_sum > 0.05 else 0.0

        emg_avg = 0.5 * (emg1_rms + emg2_rms)
        tip_avg = tip_sum / 4.0
        f_grip = 0.45 * emg_avg + 0.35 * fmg_mean + 0.20 * tip_avg

        # ── 3. 장기 1.0초: 손목 IMU 자이로 (100Hz, 100프레임) ──
        g_list = list(self.gyro)
        n_g = len(g_list)
        gx = [g[0] for g in g_list]
        gy = [g[1] for g in g_list]
        gz = [g[2] for g in g_list]

        rms_axes = [
            math.sqrt(sum(v * v for v in ax) / n_g)
            for ax in (gx, gy, gz)
        ]
        gyro_rms = math.sqrt(sum(a * a + b * b + d * d for a, b, d in g_list) / n_g)

        # 주 회전축 자동 선택 (팔뚝 밴드 착용 각도와 무관하게 가장 많이 도는 축 추적)
        dom_idx = max(range(3), key=lambda k: rms_axes[k])
        dom_series = (gx, gy, gz)[dom_idx]
        gyro_dom_rms = rms_axes[dom_idx]

        # 평균(DC) 제거 후 0.5~3.0 Hz 에너지 비율 E_rot 계산
        dom_mean = sum(dom_series) / n_g
        dom_ac = [v - dom_mean for v in dom_series]
        if gyro_dom_rms < 12.0:
            e_rot = 0.0
        else:
            p_rot = sum(_dft_power(dom_ac, f) for f in _ROT_FREQS)
            p_all = sum(_dft_power(dom_ac, f) for f in _ALL_FREQS)
            e_rot = p_rot / (p_all + 1e-9)

        zc_omega = float(_count_zero_crossings(dom_series, deadband_dps=15.0))
        theta_deg = sum(abs(v) for v in dom_series) * 0.01  # Δt = 0.01s (100Hz)

        return {
            "emg1_mav": emg1_mav,
            "emg2_mav": emg2_mav,
            "emg1_rms": emg1_rms,
            "emg2_rms": emg2_rms,
            "emg_wl": emg_wl,
            "emg_ratio": emg_ratio,
            "fmg_mean": fmg_mean,
            "fmg_max": fmg_max,
            "fmg_std": fmg_std,
            "tip_T": tip_ch[0],
            "tip_I": tip_ch[1],
            "tip_M": tip_ch[2],
            "tip_P": tip_ch[3],
            "n_tip": n_tip,
            "c_tip": c_tip,
            "f_grip": f_grip,
            "gyro_rms": gyro_rms,
            "gyro_dom_rms": gyro_dom_rms,
            "e_rot": e_rot,
            "zc_omega": zc_omega,
            "theta_deg": theta_deg,
        }

    def extract_vector(self) -> list[float]:
        feats = self.extract()
        return [feats[k] for k in FEATURE_NAMES]


def rule_preview_wrench(feats: dict[str, float]) -> tuple[bool, str]:
    """Step 2 실습용 단순 규칙 미리보기 (ML 학습 전에도 원리를 바로 체감해 보기 위함)."""
    grip_ok = (feats["n_tip"] >= 2.0) or (feats["f_grip"] >= 0.28)
    rot_ok = (feats["e_rot"] >= 0.40) and (feats["zc_omega"] >= 2.0) and (feats["theta_deg"] >= 35.0)
    if grip_ok and rot_ok:
        return True, "WRENCH (파지✓ AND 반복회전✓)"
    if grip_ok and not rot_ok:
        return False, "정적 파지 (힘✓ · 회전✗)"
    if not grip_ok and rot_ok:
        return False, "빈손 흔듦 (힘✗ · 회전✓)"
    return False, "IDLE (휴식)"
