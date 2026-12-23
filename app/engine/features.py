"""두 창 특징 추출기: 짧은 창(0.25 s) = 쥐었나, 긴 창(1.5 s) = 돌렸나.

패킷(50 Hz)마다 EMG 20샘플(1 kHz)과 느린 프레임 2개(100 Hz)가 들어온다.
EMG 는 들어오는 즉시 필터(20~450 Hz + 60 Hz 노치)를 거쳐 창에 쌓인다.

패킷이 빠졌을 때 (Wi-Fi 손실, seq 로 안다)
  - max_fill_packets = 0 (v2): 순번을 보지 않고 그냥 이어 붙인다 → 끊긴 자리에서 회전 신호가 뚝 끊겨 이어진다
  - max_fill_packets > 0 (v3): 그 이하로 빠지면 느린 프레임은 앞뒤를 직선으로 이어 메우고 (EMG 는 건너뜀),
    더 길게 끊기면 창을 비우고 다시 채운다 (채우는 1.5초 동안은 판단하지 않고, 화면은 직전 상태를 유지)
"""

from __future__ import annotations

from collections import deque
from typing import Deque, Dict, List, Optional, Sequence, Tuple

from ..config import FEATURE_NAMES, WrenchConfig
from .calibration import CalibrationProfile, normalize_value
from .filters import DualEmgConditioner
from .grip import extract_grip_features
from .motion import extract_kinematics_features


class DualWindowExtractor:
    def __init__(
        self,
        calib: CalibrationProfile | None = None,
        cfg: WrenchConfig | None = None,
    ) -> None:
        self.cfg = cfg or WrenchConfig()
        self.calib = calib or CalibrationProfile()

        s = self.cfg.sampling
        self._emg_filter = DualEmgConditioner(
            fs_hz=s.emg_hz,
            cfg=self.cfg.emg_filter,
            dc_offsets=self.calib.emg_dc,
        )

        self._emg1: Deque[float] = deque(maxlen=s.emg_short_samples)
        self._emg2: Deque[float] = deque(maxlen=s.emg_short_samples)
        self._fmg: Deque[Tuple[float, float, float, float]] = deque(maxlen=s.slow_short_samples)
        self._tip: Deque[Tuple[float, float, float, float]] = deque(maxlen=s.slow_short_samples)
        self._gyro: Deque[Tuple[float, float, float]] = deque(maxlen=s.slow_long_samples)
        self._acc: Deque[Tuple[float, float, float]] = deque(maxlen=s.slow_long_samples)
        self._grip_on: Deque[float] = deque(maxlen=s.slow_long_samples)   # 프레임마다 1 = 쥐고 있음 (v3 θ_grip)
        self._packet_count = 0
        self._last_seq: Optional[int] = None
        # 끊김 통계 (대시보드 표시용)
        self.missing_packets = 0
        self.filled_packets = 0
        self.window_resets = 0
        self.late_packets = 0

    def reset(self) -> None:
        self._emg_filter.reset()
        self._clear_windows()
        self._packet_count = 0
        self._last_seq = None

    def _clear_windows(self) -> None:
        self._emg1.clear()
        self._emg2.clear()
        self._fmg.clear()
        self._tip.clear()
        self._gyro.clear()
        self._acc.clear()
        self._grip_on.clear()

    # ── 패킷 넣기 ──

    def push_packet(
        self,
        emg1_raw: Sequence[float],
        emg2_raw: Sequence[float],
        slow_frames: Sequence[dict],
        seq: Optional[int] = None,
    ) -> bool:
        """패킷 하나를 넣는다. 늦게 온(순서가 뒤바뀐) 패킷이나 중복이면 버리고 False."""
        max_fill = self.cfg.sampling.max_fill_packets
        if max_fill > 0 and seq is not None:
            if self._last_seq is not None:
                gap = (int(seq) - self._last_seq) & 0xFFFF        # seq 는 16비트라 65535 다음은 0
                if gap == 0 or gap >= 0x8000:
                    self.late_packets += 1
                    return False
                missing = gap - 1
                if missing > 0:
                    self.missing_packets += missing
                    if missing <= max_fill and self._gyro:
                        self._fill_gap(missing, slow_frames[0])
                    else:
                        self._clear_windows()
                        self._emg_filter.reset()
                        self.window_resets += 1
            self._last_seq = int(seq)

        e1_f, e2_f = self._emg_filter.process_pair(emg1_raw, emg2_raw)
        self._emg1.extend(e1_f)
        self._emg2.extend(e2_f)
        for fr in slow_frames:
            self._append_frame(fr)
        self._packet_count += 1
        return True

    def _append_frame(self, fr: dict) -> None:
        bx, by, bz = self.calib.gyro_bias
        fmg, tip = fr["fmg"], fr["tip"]
        gx, gy, gz = fr["gyro_dps"]
        ax, ay, az = fr["acc_g"]
        self._fmg.append((float(fmg[0]), float(fmg[1]), float(fmg[2]), float(fmg[3])))
        self._tip.append((float(tip[0]), float(tip[1]), float(tip[2]), float(tip[3])))
        self._gyro.append((float(gx) - bx, float(gy) - by, float(gz) - bz))
        self._acc.append((float(ax), float(ay), float(az)))
        self._grip_on.append(self._grip_flag(self._fmg[-1], self._tip[-1]))

    def _grip_flag(self, fmg: Sequence[float], tip: Sequence[float]) -> float:
        """이 프레임에 쥐고 있나: 손끝 하나라도 ≥ 0.15, 또는 팔뚝 압력 평균 ≥ 0.35."""
        c, g = self.calib, self.cfg.grip
        tip_max = max(normalize_value(tip[i], c.tip_rest[i], c.tip_grip[i], g.min_force_span, g.norm_clip_max) for i in range(4))
        fmg_mean = sum(normalize_value(fmg[i], c.fmg_rest[i], c.fmg_grip[i], g.min_force_span, g.norm_clip_max) for i in range(4)) / 4.0
        return 1.0 if (tip_max >= g.active_tip_threshold or fmg_mean >= g.grip_fmg_on) else 0.0

    def _fill_gap(self, missing_packets: int, next_frame: dict) -> None:
        """빠진 패킷 수 × 2 프레임을 직전 프레임과 다음 프레임 사이 직선으로 메운다."""
        bx, by, bz = self.calib.gyro_bias
        last = (self._fmg[-1], self._tip[-1], self._gyro[-1], self._acc[-1])
        g = next_frame["gyro_dps"]
        nxt = (
            tuple(float(v) for v in next_frame["fmg"]),
            tuple(float(v) for v in next_frame["tip"]),
            (float(g[0]) - bx, float(g[1]) - by, float(g[2]) - bz),
            tuple(float(v) for v in next_frame["acc_g"]),
        )
        n = 2 * missing_packets
        for i in range(1, n + 1):
            w = i / (n + 1)
            mix = [tuple(a + (b - a) * w for a, b in zip(lo, hi)) for lo, hi in zip(last, nxt)]
            self._fmg.append(mix[0])
            self._tip.append(mix[1])
            self._gyro.append(mix[2])
            self._acc.append(mix[3])
            self._grip_on.append(self._grip_flag(mix[0], mix[1]))
        self._packet_count += missing_packets
        self.filled_packets += missing_packets

    # ── 상태 ──

    @property
    def ready(self) -> bool:
        """긴 창(1.5 s)과 짧은 창(0.25 s)이 다 찼나."""
        s = self.cfg.sampling
        return (
            len(self._gyro) >= s.slow_long_samples
            and len(self._fmg) >= s.slow_short_samples
            and len(self._emg1) >= s.emg_short_samples
        )

    @property
    def fill_ratio(self) -> float:
        """긴 창이 얼마나 찼나 (0~1). 끊긴 뒤 다시 채우는 진행률 표시용."""
        return min(1.0, len(self._gyro) / float(self.cfg.sampling.slow_long_samples))

    @property
    def packet_count(self) -> int:
        return self._packet_count

    def latest_levels(self) -> Dict[str, List[float]]:
        """화면 그래프용: 마지막 패킷의 손끝·팔뚝 압력(0~1), EMG 세기(0~1), 자이로[°/s]·가속도[g]."""
        c, g = self.calib, self.cfg.grip
        nv = lambda v, lo, hi, span: normalize_value(v, lo, hi, span, g.norm_clip_max)
        tip = [nv(self._tip[-1][i], c.tip_rest[i], c.tip_grip[i], g.min_force_span) for i in range(4)] if self._tip else [0.0] * 4
        fmg = [nv(self._fmg[-1][i], c.fmg_rest[i], c.fmg_grip[i], g.min_force_span) for i in range(4)] if self._fmg else [0.0] * 4
        emg = []
        for ch, buf in ((0, self._emg1), (1, self._emg2)):
            tail = list(buf)[-20:]
            rms = (sum(v * v for v in tail) / len(tail)) ** 0.5 if tail else 0.0
            emg.append(nv(rms, c.emg_rest[ch], c.emg_grip[ch], g.min_emg_span))
        return {
            "tip": tip, "fmg": fmg, "emg": emg,
            "gyro": list(self._gyro[-1]) if self._gyro else [0.0, 0.0, 0.0],
            "acc": list(self._acc[-1]) if self._acc else [0.0, 0.0, 0.0],
        }

    # ── 특징 ──

    def extract_dict(self) -> Dict[str, float]:
        grip = extract_grip_features(
            emg1_filtered=list(self._emg1),
            emg2_filtered=list(self._emg2),
            fmg_frames=list(self._fmg),
            tip_frames=list(self._tip),
            calib=self.calib,
            cfg=self.cfg.grip,
        )
        acc_list = list(self._acc)
        gyro_list = list(self._gyro)
        kin = extract_kinematics_features(
            gyro_series=gyro_list,
            acc_series=acc_list,
            fs_hz=self.cfg.sampling.slow_hz,
            cfg=self.cfg.kinematics,
            grip_series=list(self._grip_on) if self.cfg.kinematics.extended else None,
        )
        # 단기 창(0.25 s) 팔뚝 자세(단위 중력 벡터) & 순간 회전속도 — 받히기 vs 누르기 & 드라이버 즉각 판별
        n_s = max(1, self.cfg.sampling.slow_short_samples)
        a_short = acc_list[-n_s:]
        if a_short:
            inv_a = 1.0 / len(a_short)
            ax = sum(v[0] for v in a_short) * inv_a
            ay = sum(v[1] for v in a_short) * inv_a
            az = sum(v[2] for v in a_short) * inv_a
            an = (ax * ax + ay * ay + az * az) ** 0.5
            if an > 0.05:
                grav = {"grav_x": ax / an, "grav_y": ay / an, "grav_z": az / an}
            else:
                grav = {"grav_x": 0.0, "grav_y": 0.0, "grav_z": 1.0}
        else:
            grav = {"grav_x": 0.0, "grav_y": 0.0, "grav_z": 1.0}
        g_short = gyro_list[-n_s:]
        short_gyro_rms = (
            (sum(v[0] * v[0] + v[1] * v[1] + v[2] * v[2] for v in g_short) / len(g_short)) ** 0.5
            if g_short else 0.0
        )
        return {**grip, **kin, **grav, "short_gyro_rms": short_gyro_rms}

    def extract_vector(self, names: Sequence[str] = FEATURE_NAMES) -> List[float]:
        feats = self.extract_dict()
        return [feats[name] for name in names]
