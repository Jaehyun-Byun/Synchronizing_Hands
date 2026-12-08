"""가짜 몸과 센서: 손을 움직이면 센서에 무엇이 찍히는지 물리대로 계산한다.

    손 자세 R(t)·IMU 위치 p(t) (1 kHz) ──미분──▶ 각속도·가속도(+중력) ─▶ MPU-6050 16비트
    손끝 힘 F(t)                         ──FSR 저항·분압──────────────────▶ MCP3008 10비트
    팔뚝 근육 활성 a(t)                  ──FMG 압력 / EMG 원신호───────────▶ 10비트 / 12비트

동작(actions.py)은 "손이 어디서 어떻게 움직이고 얼마나 쥐는지"만 정한다.
여기 SensorRig 가 그걸 Pico 가 보내는 'W1' 패킷과 똑같은 SensorPacket 으로 바꾼다.
그래서 시뮬레이터 → 판단 엔진 경로가 실제 장갑 → 판단 엔진 경로와 같다.

현실에서 생기는 것들을 일부러 넣었다:
  IMU   : 장착 기울기, 영점(바이어스)과 그 표류, 잡음, 16비트 양자화, ±500°/s·±4 g 포화,
          망치 충격의 고주파 떨림(DLPF를 안 켜면 100 Hz로 읽을 때 접혀 들어온다)
  손끝  : FSR 비선형(문턱 0.15 N, 포화), 센서가 손끝 힘의 일부만 받음, 장갑 천 눌림, 크리프
  FMG   : 슬리브 조임 기본값, 굽힘·폄 쪽 채널 차이, 팔뚝 비틀림에 따른 값 변화, 크리프, 미끄러짐
  EMG   : 대역 제한 잡음(근육), 굽힘↔폄 섞임, 60 Hz 험, 팔 움직임 잡음, 전극 튐, DC 표류, 12비트
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.signal import butter, lfilter, sosfilt

from ..link.packets import SensorPacket

FS = 1000                      # 내부 계산 속도 [Hz] (EMG 샘플링과 같다)
DT = 1.0 / FS
G = 9.81
FINGERS = ("엄지", "검지", "중지", "약지", "소지")
FINGER_SETS = {"TIMP": (0, 1, 2, 4), "TIMR": (0, 1, 2, 3)}  # 손끝 FSR 4개가 붙은 손가락


# ───────────────────────── 회전 계산 도우미 ─────────────────────────

def skew_n(v: np.ndarray) -> np.ndarray:
    """(N,3) 벡터 → (N,3,3) 외적 행렬."""
    v = np.atleast_2d(v)
    k = np.zeros((len(v), 3, 3))
    x, y, z = v[:, 0], v[:, 1], v[:, 2]
    k[:, 0, 1], k[:, 0, 2] = -z, y
    k[:, 1, 0], k[:, 1, 2] = z, -x
    k[:, 2, 0], k[:, 2, 1] = -y, x
    return k


def expmap(rv: np.ndarray) -> np.ndarray:
    """회전 벡터 (N,3) [rad] → 회전 행렬 (N,3,3)."""
    rv = np.atleast_2d(np.asarray(rv, dtype=float))
    th = np.linalg.norm(rv, axis=1)
    k = rv / np.where(th > 1e-12, th, 1.0)[:, None]
    kk = skew_n(k)
    s = np.sin(th)[:, None, None]
    c = np.cos(th)[:, None, None]
    return np.eye(3) + s * kk + (1.0 - c) * (kk @ kk)


def logmap(r: np.ndarray) -> np.ndarray:
    """회전 행렬 (3,3) → 회전 벡터 (3,)."""
    c = (np.trace(r) - 1.0) * 0.5
    th = float(np.arccos(np.clip(c, -1.0, 1.0)))
    if th < 1e-9:
        return np.zeros(3)
    v = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]])
    s = np.sin(th)
    if s < 1e-6:  # 180° 근처: 대각 성분으로 축을 찾는다
        axis = np.sqrt(np.clip((np.diag(r) + 1.0) * 0.5, 0.0, None))
        return axis / (np.linalg.norm(axis) or 1.0) * th
    return v / (2.0 * s) * th


def rot_axis(axis: Sequence[float], ang: np.ndarray) -> np.ndarray:
    """고정 축 axis 둘레로 각 ang (N,) [rad] 만큼 돈 회전 행렬 (N,3,3)."""
    a = np.asarray(axis, dtype=float)
    a = a / (np.linalg.norm(a) or 1.0)
    return expmap(np.outer(np.atleast_1d(ang), a))


def unit(v: Sequence[float]) -> np.ndarray:
    a = np.asarray(v, dtype=float)
    return a / (np.linalg.norm(a) or 1.0)


def frame_from(z_axis: Sequence[float], x_hint: Sequence[float]) -> np.ndarray:
    """손 좌표계(열 = 손의 x·y·z 축을 세계 좌표로 쓴 것). z = 손등 방향, x = 손가락 방향."""
    z = unit(z_axis)
    x = np.asarray(x_hint, dtype=float) - np.dot(x_hint, z) * z
    if np.linalg.norm(x) < 1e-6:
        x = np.cross(z, [0.0, 0.0, 1.0]) if abs(z[2]) < 0.9 else np.cross(z, [1.0, 0.0, 0.0])
    x = unit(x)
    y = np.cross(z, x)
    return np.column_stack([x, y, z])


def min_jerk(n: int) -> np.ndarray:
    """0→1 최소 저크 곡선 (사람 팔 움직임의 표준 모양). 양 끝 속도·가속도 0."""
    if n <= 1:
        return np.ones(max(n, 0))
    s = np.linspace(0.0, 1.0, n)
    return s ** 3 * (10.0 - 15.0 * s + 6.0 * s * s)


def band_noise(rng: np.random.Generator, n: int, lo: float, hi: float, rms: float, taper_s: float = 0.25) -> np.ndarray:
    """lo~hi Hz 대역 가우스 잡음 (n 샘플, 1 kHz). 양 끝은 0으로 부드럽게 붙인다."""
    if n < 8 or rms <= 0.0:
        return np.zeros(max(n, 0))
    spec = rng.normal(size=n // 2 + 1) + 1j * rng.normal(size=n // 2 + 1)
    f = np.fft.rfftfreq(n, DT)
    spec[(f < lo) | (f > hi)] = 0.0
    x = np.fft.irfft(spec, n)
    sd = float(x.std())
    if sd <= 0.0:
        return np.zeros(n)
    x *= rms / sd
    m = min(int(taper_s * FS), n // 2)
    if m > 2:
        w = min_jerk(m)
        x[:m] *= w
        x[-m:] *= w[::-1]
    return x


# ───────────────────────── 사람·착용 상태 ─────────────────────────

@dataclass
class Person:
    """한 사람 + 그날 장갑·슬리브를 낀 상태. 날마다(다시 낄 때마다) 일부가 바뀐다."""

    name: str
    hand_force: Tuple[float, ...]   # 꽉 쥘 때 손끝 힘 [N] (엄 검 중 약 소)
    fsr_cover: Tuple[float, ...]    # 손끝 FSR이 실제로 받는 힘의 비율 (센서가 끝에서 얼마나 비켜 붙었나)
    fsr_preload: Tuple[float, ...]  # 장갑 천이 누르는 힘 [N]
    emg_mvc_rms: Tuple[float, float]  # 최대 힘일 때 EMG RMS [ADC count] (굽힘근, 폄근)
    emg_noise: float                # 증폭기 바닥 잡음 RMS [count]
    emg_dc: Tuple[float, float]     # 무신호 중심값 [count]
    hum: float                      # 60 Hz 험 진폭 [count]
    artifact: float                 # 팔 가속도 1 g 당 움직임 잡음 [count]
    pops_per_min: float             # 전극 튐 빈도
    fmg_base: Tuple[float, ...]     # 슬리브 조임으로 생기는 기본 압력 [N]
    fmg_gain: Tuple[float, ...]     # 근육 최대 수축 때 더해지는 압력 [N]
    fmg_wflex: Tuple[float, ...]    # 채널별 굽힘근 반응 (CH0·1 = 안쪽)
    fmg_wext: Tuple[float, ...]     # 채널별 폄근 반응 (CH2·3 = 바깥쪽)
    fmg_wroll: Tuple[float, ...]    # 팔뚝 비틀림(엎침·뒤침)에 따른 압력 변화
    mount_rv: Tuple[float, float, float]  # IMU가 손등에 붙은 기울기 (회전 벡터, rad)
    gyro_bias: Tuple[float, float, float]  # [°/s]
    acc_bias: Tuple[float, float, float]   # [g]
    tremor_dps: float               # 가만히 있을 때 손 떨림 [°/s RMS]
    speed: float                    # 동작 빠르기 배율
    wrench_lever: float             # 렌치: 볼트 축 ~ 손등 IMU 거리 [m]
    allen_lever: float              # 육각렌치: 볼트 축 ~ 손등 IMU 거리 [m]
    driver_offset: float            # 드라이버: 드라이버 축 ~ 손등 IMU 거리 [m]


def sample_person(rng: np.random.Generator, name: str) -> Person:
    """현실 범위 안에서 한 사람을 무작위로 만든다."""
    u = rng.uniform
    strength = u(0.75, 1.25)
    base_force = np.array([13.0, 11.0, 10.0, 7.0, 5.5]) * strength
    p = Person(
        name=name,
        hand_force=tuple(float(x) for x in base_force * u(0.85, 1.15, 5)),
        fsr_cover=(0.0,) * 5,
        fsr_preload=(0.0,) * 5,
        emg_mvc_rms=(0.0, 0.0),
        emg_noise=float(u(3.0, 9.0)),
        emg_dc=(0.0, 0.0),
        hum=0.0,
        artifact=0.0,
        pops_per_min=float(u(0.1, 1.2)),
        fmg_base=(0.0,) * 4,
        fmg_gain=(0.0,) * 4,
        fmg_wflex=tuple(float(x) for x in np.array([1.0, 0.8, 0.3, 0.15]) * u(0.75, 1.25, 4)),
        fmg_wext=tuple(float(x) for x in np.array([0.15, 0.3, 0.85, 1.0]) * u(0.75, 1.25, 4)),
        fmg_wroll=tuple(float(x) for x in u(-0.25, 0.25, 4)),
        mount_rv=(0.0, 0.0, 0.0),
        gyro_bias=(0.0, 0.0, 0.0),
        acc_bias=(0.0, 0.0, 0.0),
        tremor_dps=float(u(0.8, 2.5)),
        speed=float(u(0.8, 1.25)),
        wrench_lever=float(u(0.12, 0.22)),
        allen_lever=float(u(0.07, 0.12)),
        driver_offset=float(u(0.02, 0.04)),
    )
    return don(p, rng)


def don(person: Person, rng: np.random.Generator) -> Person:
    """장갑·슬리브를 새로 낀다 (다른 날). 센서 위치·조임·전극 접촉이 바뀐다."""
    u = rng.uniform
    mvc = u(140.0, 380.0)
    tilt_axis = unit(rng.normal(size=3))
    return replace(
        person,
        fsr_cover=tuple(float(x) for x in u(0.35, 0.95, 5)),
        fsr_preload=tuple(float(x) for x in u(0.0, 0.25, 5)),
        emg_mvc_rms=(float(mvc), float(mvc * u(0.55, 0.9))),
        emg_dc=(float(u(1950.0, 2150.0)), float(u(1950.0, 2150.0))),
        hum=float(u(8.0, 70.0)),
        artifact=float(u(40.0, 220.0)),
        fmg_base=tuple(float(x) for x in u(0.25, 1.6, 4)),
        fmg_gain=tuple(float(x) for x in u(3.0, 8.0, 4)),
        mount_rv=tuple(float(x) for x in tilt_axis * np.radians(u(4.0, 22.0))),
        gyro_bias=tuple(float(x) for x in rng.normal(0.0, 1.5, 3)),
        acc_bias=tuple(float(x) for x in rng.normal(0.0, 0.02, 3)),
    )


# ───────────────────────── 동작 조각 ─────────────────────────

@dataclass
class Segment:
    """동작 한 토막 (1 kHz 배열). actions.py 가 만들고 SensorRig 가 센서 값으로 바꾼다."""

    action: str                    # 예: "wrench_ratchet"
    label: str                     # 학습 라벨 (IDLE / WRENCH / GRIP_STILL / WAVE_EMPTY / OTHER_TOOL / "")
    sub: str                       # 세부 라벨 (예: wrench_power_ratchet)
    R: np.ndarray                  # (N,3,3) 손 자세 (세계 ← 손)
    p: np.ndarray                  # (N,3) 손등 IMU 위치 [m]
    force: np.ndarray              # (N,5) 손끝 접촉 힘 [N]
    act: np.ndarray                # (N,2) 팔뚝 근육 활성 0~1 (굽힘근, 폄근)
    wrench: np.ndarray             # (N,) 정답: 렌치를 실제로 돌리는 구간
    impacts: List[Tuple[int, float, float, float]] = field(default_factory=list)  # (위치, 최대 g, 떨림 Hz, 감쇠 s)

    @property
    def n(self) -> int:
        return int(len(self.p))


@dataclass(frozen=True)
class Truth:
    """패킷 하나에 대한 정답 (평가용)."""

    t_ms: int
    wrench: bool
    action: str
    label: str
    sub: str


# ───────────────────────── 센서 모델 ─────────────────────────

def fsr_counts(force_n: np.ndarray, r_div_kohm: float = 10.0, k_kohm: float = 6.0,
               exponent: float = 0.85, f_break: float = 0.15) -> np.ndarray:
    """FSR(힘 → 저항) + 분압 저항 → MCP3008 10비트 값.

    FSR 저항 ≈ k / F^0.85 (문턱 힘 아래는 끊김). 분압: V = 3.3 · R_div / (R_div + R_fsr).
    """
    x = np.maximum(np.asarray(force_n, dtype=float) - f_break, 0.0)
    rg = r_div_kohm * (x ** exponent) / k_kohm
    return 1023.0 * rg / (1.0 + rg)


_EMG_SOS = butter(2, [30.0, 160.0], btype="bandpass", fs=FS, output="sos")
_ART_SOS = butter(2, [0.8, 25.0], btype="bandpass", fs=FS, output="sos")
_TREM_SOS = butter(2, [7.5, 12.0], btype="bandpass", fs=FS, output="sos")
_DLPF_SOS = butter(2, 42.0, btype="lowpass", fs=FS, output="sos")   # MPU-6050 DLPF_CFG=3 근사
_SLOW_B, _SLOW_A = butter(1, 0.08, fs=FS)                              # 험 세기 변화 (아주 느림)


def _unit_gain(sos: np.ndarray) -> float:
    x = np.random.default_rng(7).normal(size=40000)
    return 1.0 / float(sosfilt(sos, x)[2000:].std())


_EMG_NORM = _unit_gain(_EMG_SOS)
_TREM_NORM = _unit_gain(_TREM_SOS)


# 숙련자 Pico 펌웨어가 IMU 내부 저역 필터(DLPF ~44 Hz, MPU-6050 0x1A=3)를 켜는지. 펌웨어를 바꾸면 여기도 바꾼다.
FIRMWARE_DLPF = True


class SensorRig:
    """동작 조각을 받아 'W1' 패킷(50 Hz, EMG 20샘플 × 2 + 느린 센서 2프레임)으로 바꾼다.

    상태(필터, 표류, 크리프, 시간)를 들고 있어서 조각을 이어 붙여도 신호가 끊기지 않는다.
    dlpf 를 주지 않으면 FIRMWARE_DLPF (지금 펌웨어 wrench_sender.py 와 같은 설정).
    """

    def __init__(self, person: Person, rng: np.random.Generator, dlpf: Optional[bool] = None,
                 finger_set: str = "TIMP", start_ms: int = 0) -> None:
        self.person = person
        self.rng = rng
        self.dlpf = FIRMWARE_DLPF if dlpf is None else dlpf
        self.fingers = FINGER_SETS[finger_set]
        self.t_ms = start_ms
        self.seq = 0
        self.mount = expmap(np.asarray(person.mount_rv))[0]
        self._prev_R: np.ndarray | None = None
        self._prev_p: np.ndarray | None = None
        z2 = lambda *shape: np.zeros((_EMG_SOS.shape[0], 2) + shape)
        self._zi_emg = [z2(), z2()]
        self._zi_art = z2()
        self._zi_trem = z2(3)
        self._zi_dlpf_g = np.zeros((_DLPF_SOS.shape[0], 2, 3))   # 저역 필터는 1단 (대역 필터는 2단)
        self._zi_dlpf_a = np.zeros((_DLPF_SOS.shape[0], 2, 3))
        self._zi_hum = np.zeros(1)
        self._dc_walk = np.zeros(2)
        self._pop_level = np.zeros(2)
        self._gyro_walk = np.zeros(3)
        self._fsr_loaded_s = np.zeros(4)
        self._fmg_loaded_s = np.zeros(4)
        self._fmg_drift = np.ones(4)
        self._art_dir = unit(rng.normal(size=3))
        self._gyro_scale = 1.0 + rng.normal(0.0, 0.015, 3)
        self._acc_scale = 1.0 + rng.normal(0.0, 0.01, 3)
        self._hum_phase = rng.uniform(0.0, 2.0 * np.pi)
        self._ring: List[Tuple[int, float, float, float, np.ndarray]] = []  # 진행 중인 충격 떨림
        # 실험용 외란 (세션 중간에 켤 수 있다)
        self.sleeve_slip = 0.0      # FMG 기본값 감소 비율 (0.2 = 20 % 느슨해짐)
        self.hum_boost = 1.0        # 험 배율 (금속 공구를 만지면 커질 수 있다)

    def don_again(self, person: Person) -> None:
        """같은 리그로 다른 착용 상태를 이어서 쓸 때."""
        self.person = person
        self.mount = expmap(np.asarray(person.mount_rv))[0]

    # ── 메인: 조각 → 패킷 ──
    def render(self, seg: Segment) -> Tuple[List[SensorPacket], List[Truth]]:
        n = seg.n - seg.n % 20
        if n <= 0:
            return [], []
        R, p = seg.R[:n], seg.p[:n]
        ps = self.person
        rng = self.rng
        if self._prev_R is None:
            self._prev_R = np.repeat(R[:1], 1, axis=0)
            self._prev_p = np.repeat(p[:1], 2, axis=0)

        # 1) 각속도: 직전 자세 → 지금 자세 (손 좌표계) [rad/s]
        rx = np.concatenate([self._prev_R[-1:], R], axis=0)
        mrel = np.transpose(rx[:-1], (0, 2, 1)) @ rx[1:]
        w_h = 0.5 * np.stack([mrel[:, 2, 1] - mrel[:, 1, 2],
                              mrel[:, 0, 2] - mrel[:, 2, 0],
                              mrel[:, 1, 0] - mrel[:, 0, 1]], axis=1) / DT
        # 2) 가속도: 위치의 2차 차분 [m/s^2] → 비력(가속도계가 재는 값) = a + 중력 반대방향
        px = np.concatenate([self._prev_p[-2:], p], axis=0)
        a_w = (px[2:] - 2.0 * px[1:-1] + px[:-2]) / (DT * DT)
        f_w = a_w + np.array([0.0, 0.0, G])
        f_h = np.einsum("nji,nj->ni", R, f_w) / G
        # 3) 손 떨림 (8~12 Hz), 힘을 줄수록 커진다
        effort = np.clip(seg.act[:n, 0], 0.0, 1.0)
        white = rng.normal(size=(n, 3))
        trem, self._zi_trem = sosfilt(_TREM_SOS, white, axis=0, zi=self._zi_trem)
        w_h = w_h + np.radians(trem * _TREM_NORM * ps.tremor_dps * (1.0 + 2.5 * effort)[:, None])
        # 4) 충격 (망치·발 디딤·책상 두드림): 짧은 큰 가속 + 고주파 떨림
        for idx, peak_g, ring_hz, decay in seg.impacts:
            if 0 <= idx < n:
                d = unit(rng.normal(size=3) * 0.3 + np.array([0.0, 0.0, 1.0]))
                self._ring.append((idx, peak_g, ring_hz, decay, d))   # idx = 이번 조각 기준 시작 위치
        if self._ring:
            t_idx = np.arange(n)
            keep = []
            for s0, peak_g, ring_hz, decay, d in self._ring:
                tt = (t_idx - s0) * DT
                on = tt >= 0.0
                env = np.where(on, np.exp(-np.maximum(tt, 0.0) / decay), 0.0)
                spike = np.where(on & (tt < 0.006), np.sin(np.pi * np.clip(tt, 0.0, 0.006) / 0.006), 0.0)
                ring = env * np.sin(2.0 * np.pi * ring_hz * tt)
                f_h += np.outer(peak_g * (spike + 0.35 * ring), d)
                w_h += np.outer(np.radians(peak_g * 9.0 * ring), unit(np.cross(d, [1.0, 0.0, 0.0]) + 1e-3))
                if tt[-1] < 6.0 * decay:
                    keep.append((s0 - n, peak_g, ring_hz, decay, d))   # 다음 조각 기준으로 옮김
            self._ring = keep
        # 5) 장착 기울기 → 센서 좌표계
        w_s = w_h @ self.mount
        f_s = f_h @ self.mount
        if self.dlpf:
            w_s, self._zi_dlpf_g = sosfilt(_DLPF_SOS, w_s, axis=0, zi=self._zi_dlpf_g)
            f_s, self._zi_dlpf_a = sosfilt(_DLPF_SOS, f_s, axis=0, zi=self._zi_dlpf_a)

        n_fr = n // 10
        i_imu = np.arange(n_fr) * 10 + 4
        i_fmg = np.arange(n_fr) * 10 + 0
        i_tip = np.arange(n_fr) * 10 + 2

        # 6) IMU 값 (바이어스 표류 + 잡음 + 배율 오차 + 16비트 + 포화)
        self._gyro_walk += rng.normal(0.0, 0.015 * np.sqrt(n * DT), 3)
        temp = 0.25 * np.sin(2.0 * np.pi * (self.t_ms / 1000.0) / 600.0)
        g_noise = 0.06 if self.dlpf else 0.2
        a_noise = 0.003 if self.dlpf else 0.008
        gyro = (np.degrees(w_s[i_imu]) * self._gyro_scale + np.asarray(ps.gyro_bias) + self._gyro_walk + temp
                + rng.normal(0.0, g_noise, (n_fr, 3)))
        acc = f_s[i_imu] * self._acc_scale + np.asarray(ps.acc_bias) + rng.normal(0.0, a_noise, (n_fr, 3))
        gyro_q = np.clip(np.round(gyro * 65.5), -32768, 32767) / 65.5
        acc_q = np.clip(np.round(acc * 8192.0), -32768, 32767) / 8192.0

        # 7) 손끝 FSR (선택된 손가락 4개)
        f_tip = seg.force[:n][i_tip][:, self.fingers]
        cover = np.asarray(ps.fsr_cover)[list(self.fingers)]
        pre = np.asarray(ps.fsr_preload)[list(self.fingers)]
        f_sensor = f_tip * cover * (1.0 + 0.06 * rng.normal(size=f_tip.shape)) + pre
        tips = np.zeros_like(f_sensor)
        for j in range(n_fr):
            loaded = f_sensor[j] > 1.0
            self._fsr_loaded_s = np.where(loaded, self._fsr_loaded_s + 0.01, self._fsr_loaded_s * 0.9)
            creep = 1.0 + 0.045 * np.log10(1.0 + self._fsr_loaded_s)
            tips[j] = fsr_counts(f_sensor[j] * creep)
        tips = np.clip(np.round(tips + rng.normal(0.0, 1.2, tips.shape)), 0, 1023)

        # 8) 팔뚝 FMG 4ch: 조임 + 근육 부풀음 + 팔뚝 비틀림 + 크리프·미끄러짐
        act = np.clip(seg.act[:n][i_fmg], 0.0, 1.0)
        roll = np.arctan2(R[i_fmg, 2, 1], R[i_fmg, 2, 2])
        base = np.asarray(ps.fmg_base) * (1.0 - self.sleeve_slip)
        drive = (np.outer(act[:, 0] ** 1.1, ps.fmg_wflex) + np.outer(act[:, 1] ** 1.1, ps.fmg_wext)
                 + np.outer(np.sin(roll), ps.fmg_wroll))
        pressure = base + np.asarray(ps.fmg_gain) * (1.0 - 0.5 * self.sleeve_slip) * np.clip(drive, -0.3, None)
        self._fmg_drift *= np.exp(rng.normal(0.0, 0.0004 * np.sqrt(n_fr), 4))
        fmg = np.zeros_like(pressure)
        for j in range(n_fr):
            self._fmg_loaded_s += 0.01
            creep = 1.0 + 0.03 * np.log10(1.0 + self._fmg_loaded_s / 5.0)
            fmg[j] = fsr_counts(np.maximum(pressure[j], 0.0) * creep * self._fmg_drift, r_div_kohm=3.3)
        fmg = np.clip(np.round(fmg + rng.normal(0.0, 1.5, fmg.shape)), 0, 1023)

        # 9) EMG 2ch (1 kHz): 근육 잡음 + 섞임 + 험 + 움직임 잡음 + 전극 튐 + DC 표류
        a = np.clip(seg.act[:n], 0.0, 1.0)
        amp_f = ps.emg_mvc_rms[0] * a[:, 0] ** 0.85
        amp_e = ps.emg_mvc_rms[1] * a[:, 1] ** 0.85
        n1, self._zi_emg[0] = sosfilt(_EMG_SOS, rng.normal(size=n), zi=self._zi_emg[0])
        n2, self._zi_emg[1] = sosfilt(_EMG_SOS, rng.normal(size=n), zi=self._zi_emg[1])
        s_f = amp_f * n1 * _EMG_NORM
        s_e = amp_e * n2 * _EMG_NORM
        ch = np.stack([s_f + 0.22 * s_e, s_e + 0.28 * s_f], axis=1)
        ch += rng.normal(0.0, ps.emg_noise, (n, 2))
        t = (self.t_ms + np.arange(n)) * DT
        slow, self._zi_hum = lfilter(_SLOW_B, _SLOW_A, rng.normal(0.0, 40.0, n), zi=self._zi_hum)
        hum_amp = ps.hum * self.hum_boost * (1.0 + 0.3 * np.tanh(slow))
        hum = hum_amp * (np.sin(2.0 * np.pi * 60.0 * t + self._hum_phase)
                         + 0.25 * np.sin(2.0 * np.pi * 180.0 * t + 2.0 * self._hum_phase))
        ch += np.stack([hum, 0.8 * hum], axis=1)
        art, self._zi_art = sosfilt(_ART_SOS, (a_w @ self._art_dir) / G, zi=self._zi_art)
        ch += np.outer(art * ps.artifact, [1.0, 0.85])
        pops = (rng.random((n, 2)) < ps.pops_per_min / 60000.0) * rng.choice([-1.0, 1.0], (n, 2)) * rng.uniform(150, 600, (n, 2))
        decay = np.exp(-DT / 0.12)
        for c in range(2):
            lvl, _ = lfilter([1.0], [1.0, -decay], pops[:, c], zi=[self._pop_level[c] * decay])
            ch[:, c] += lvl
            self._pop_level[c] = lvl[-1]
        walk = np.cumsum(rng.normal(0.0, 0.6 * np.sqrt(DT), (n, 2)), axis=0) + self._dc_walk
        self._dc_walk = walk[-1]
        ch += np.asarray(ps.emg_dc) + walk
        emg = np.clip(np.round(ch), 0, 4095).astype(int)

        # 10) 패킷으로 묶기 (50 Hz: EMG 20샘플 × 2 + 느린 프레임 2개)
        packets: List[SensorPacket] = []
        truths: List[Truth] = []
        for k in range(n // 20):
            frames = []
            for j in (2 * k, 2 * k + 1):
                frames.append({
                    "fmg": tuple(float(v) for v in fmg[j]),
                    "tip": tuple(float(v) for v in tips[j]),
                    "acc_g": tuple(float(v) for v in acc_q[j]),
                    "gyro_dps": tuple(float(v) for v in gyro_q[j]),
                })
            sl = slice(20 * k, 20 * k + 20)
            packets.append(SensorPacket(
                seq=self.seq & 0xFFFF,
                t_ms=(self.t_ms + 20 * k + 19) & 0xFFFFFFFF,
                emg1=tuple(int(v) for v in emg[sl, 0]),
                emg2=tuple(int(v) for v in emg[sl, 1]),
                slow_frames=tuple(frames),
            ))
            mid = 20 * k + 10
            truths.append(Truth(self.t_ms + 20 * k + 19, bool(seg.wrench[mid]), seg.action, seg.label, seg.sub))
            self.seq += 1

        self._prev_R = R[-1:].copy()
        self._prev_p = p[-2:].copy()
        self.t_ms += n
        return packets, truths


def summarize_person(p: Person) -> Dict[str, str]:
    """사람·착용 상태를 사람이 읽을 수 있게."""
    return {
        "이름": p.name,
        "손끝 힘(N)": " ".join(f"{f:.0f}" for f in p.hand_force),
        "EMG 최대 RMS": f"{p.emg_mvc_rms[0]:.0f}/{p.emg_mvc_rms[1]:.0f}",
        "60Hz 험": f"{p.hum:.0f}",
        "IMU 기울기(°)": f"{np.degrees(np.linalg.norm(p.mount_rv)):.0f}",
        "렌치 반경(cm)": f"{p.wrench_lever * 100:.0f}",
        "육각렌치 반경(cm)": f"{p.allen_lever * 100:.0f}",
    }
