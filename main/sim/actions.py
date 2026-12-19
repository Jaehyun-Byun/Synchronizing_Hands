"""동작 레시피: "손이 어디서 어떻게 움직이고 얼마나 쥐는지"를 1 kHz로 만든다.

모든 동작은 같은 틀을 따른다.
  1) 다가가기  : 지금 손 위치 → 동작 시작 자세 (최소 저크, 0.4~1.0 s)
  2) 잡기      : 손끝 힘·근육 활성을 서서히 올림
  3) 본 동작   : 회전·스윙·흔들기 등 (렌치면 이 구간만 '정답 = 렌치')
  4) 놓기      : 힘을 서서히 뺌

회전하는 도구는 "축 + 축 위의 한 점(피벗) + 손등 IMU까지 거리"로 정한다.
손이 도구를 꽉 쥐면 손+도구가 한 덩어리로 축을 돈다. IMU가 축에서 r 만큼 떨어져 있으면
접선·구심 가속도가 생기고, 축이 수평이면 손 좌표계에서 중력 방향도 바뀐다.
이 계산은 world.py 가 자세·위치를 직접 미분해서 하므로 여기서는 궤적만 정하면 된다.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from .world import (FS, Person, Segment, band_noise, expmap, frame_from, logmap, min_jerk,
                    rot_axis, unit)

TABLE_Z = 0.75
REST_P = np.array([0.30, -0.20, TABLE_Z + 0.04])


@dataclass
class Ctx:
    """동작 사이에 이어지는 손 상태."""

    rng: np.random.Generator
    person: Person
    R: np.ndarray
    p: np.ndarray
    F: np.ndarray
    A: np.ndarray

    @classmethod
    def start(cls, rng: np.random.Generator, person: Person) -> "Ctx":
        r0 = frame_from([0.0, 0.0, 1.0], [np.cos(-0.35), np.sin(-0.35), 0.0])
        return cls(rng, person, r0, REST_P.copy(), np.zeros(5), np.array([0.03, 0.02]))


def _grip(person: Person, scale: Tuple[float, ...], k: float = 1.0) -> np.ndarray:
    return np.asarray(person.hand_force) * np.asarray(scale) * k


def _activation(person: Person, force: np.ndarray, extra_f: float = 0.0, cocon: float = 0.55,
                extra_e: float = 0.0) -> np.ndarray:
    """손끝 힘 → 팔뚝 근육 활성 (굽힘근, 폄근). 폄근은 손목을 굳히려고 같이 켜진다(동시 수축)."""
    total = np.asarray(force).sum(axis=-1) / float(np.sum(person.hand_force))
    a_f = np.clip(0.04 + 0.75 * np.clip(total, 0.0, None) ** 0.9 + extra_f, 0.0, 1.0)
    a_e = np.clip(0.03 + cocon * a_f + extra_e, 0.0, 1.0)
    return np.stack([a_f, a_e], axis=-1)


class Track:
    """조각 이어 붙이기. 각 메서드는 ctx(현재 손 상태)에서 시작해 ctx를 갱신한다."""

    def __init__(self, ctx: Ctx) -> None:
        self.ctx = ctx
        self.R: List[np.ndarray] = []
        self.p: List[np.ndarray] = []
        self.F: List[np.ndarray] = []
        self.A: List[np.ndarray] = []
        self.W: List[np.ndarray] = []
        self.impacts: List[Tuple[int, float, float, float]] = []
        self.n = 0

    def _push(self, R: np.ndarray, p: np.ndarray, F: np.ndarray, A: np.ndarray, wrench: bool | np.ndarray) -> None:
        n = len(p)
        if n == 0:
            return
        W = np.broadcast_to(np.asarray(wrench, dtype=bool), (n,)).copy()
        self.R.append(R)
        self.p.append(p)
        self.F.append(F)
        self.A.append(A)
        self.W.append(W)
        self.n += n
        c = self.ctx
        c.R, c.p, c.F, c.A = R[-1].copy(), p[-1].copy(), F[-1].copy(), A[-1].copy()

    def _ramp(self, n: int, F1: Optional[np.ndarray], A1: Optional[np.ndarray]) -> Tuple[np.ndarray, np.ndarray]:
        c = self.ctx
        s = min_jerk(n)[:, None]
        F1 = c.F if F1 is None else np.asarray(F1, dtype=float)
        A1 = c.A if A1 is None else np.asarray(A1, dtype=float)
        return c.F + (F1 - c.F) * s, c.A + (A1 - c.A) * s

    def move(self, T: float, R1: Optional[np.ndarray] = None, p1: Optional[np.ndarray] = None,
             F1=None, A1=None, wrench: bool = False) -> None:
        """최소 저크로 자세·위치 이동 (힘·활성도 같이 서서히 바꿈).

        사람 손의 한계를 넘지 않게 시간을 늘린다: 최고 각속도 ≈ 320°/s, 최고 가속도 ≈ 1.5 g.
        (최소 저크 곡선의 최고 속도 = 1.875·거리/T, 최고 가속도 = 5.77·거리/T²)
        """
        c = self.ctx
        R1 = c.R if R1 is None else R1
        p1 = c.p if p1 is None else np.asarray(p1, dtype=float)
        rv = logmap(c.R.T @ R1)
        dist = float(np.linalg.norm(p1 - c.p))
        sp = c.person.speed
        T = max(T, 1.875 * float(np.linalg.norm(rv)) / (np.radians(320.0) * sp), np.sqrt(5.77 * dist / (15.0 * sp)))
        n = max(20, int(T * FS))
        s = min_jerk(n)
        R = c.R @ expmap(np.outer(s, rv))
        p = c.p + np.outer(s, p1 - c.p)
        F, A = self._ramp(n, F1, A1)
        self._push(R, p, F, A, wrench)

    def hold(self, T: float, F1=None, A1=None, wrench: bool = False, drift_deg: float = 1.0,
             drift_cm: float = 0.3, force_jitter: float = 0.06) -> None:
        """거의 가만히 (느린 흔들림 + 힘 출렁임)."""
        n = max(20, int(T * FS))
        rng = self.ctx.rng
        rv = np.stack([band_noise(rng, n, 0.05, 1.5, np.radians(drift_deg)) for _ in range(3)], axis=1)
        dp = np.stack([band_noise(rng, n, 0.05, 1.5, drift_cm / 100.0) for _ in range(3)], axis=1)
        c = self.ctx
        R = c.R @ expmap(rv)
        p = c.p + dp
        F, A = self._ramp(n, F1, A1)
        F = F * (1.0 + band_noise(rng, n, 0.3, 6.0, force_jitter)[:, None])
        self._push(R, p, np.clip(F, 0.0, None), A, wrench)

    def orbit(self, axis: np.ndarray, pivot: np.ndarray, theta: np.ndarray, F: np.ndarray, A: np.ndarray,
              wrench: bool | np.ndarray, wobble_deg: float = 2.0) -> None:
        """현재 손을 축(axis, pivot) 둘레로 theta(t) 만큼 돌린다 (theta[0] = 0). 손+도구 한 덩어리."""
        c = self.ctx
        rax = rot_axis(axis, theta)
        R = rax @ c.R
        p = pivot + np.einsum("nij,j->ni", rax, c.p - pivot)
        n = len(theta)
        if wobble_deg > 0:
            rv = np.stack([band_noise(c.rng, n, 0.3, 4.0, np.radians(wobble_deg), taper_s=0.1) for _ in range(3)], axis=1)
            R = R @ expmap(rv)
        self._push(R, p, F, A, wrench)

    def segment(self, action: str, label: str, sub: str) -> Segment:
        if self.n % 20:
            self.hold((20 - self.n % 20) / FS + 0.02, drift_deg=0.0, drift_cm=0.0)
        R = np.concatenate(self.R)
        p = np.concatenate(self.p)
        F = np.concatenate(self.F)
        A = np.concatenate(self.A)
        W = np.concatenate(self.W)
        cut = len(p) - len(p) % 20
        return Segment(action, label, sub, R[:cut], p[:cut], F[:cut], A[:cut], W[:cut],
                       [x for x in self.impacts if x[0] < cut])


# ───────────────────────── 공통 도우미 ─────────────────────────

def _workspace_point(rng: np.random.Generator) -> np.ndarray:
    return np.array([0.42, -0.08, TABLE_Z + 0.03]) + rng.uniform(-1, 1, 3) * np.array([0.08, 0.10, 0.02])


def _bolt_axis(rng: np.random.Generator) -> np.ndarray:
    """EKET 조립: 판을 눕혀 놓으면 볼트가 수직, 세워 놓으면 수평."""
    if rng.random() < 0.6:
        base = np.array([0.0, 0.0, 1.0])
    else:
        ang = rng.uniform(np.pi * 0.6, np.pi * 1.4)
        base = np.array([np.cos(ang), np.sin(ang), 0.0])
    return unit(base + rng.normal(0.0, 0.12, 3))


def _tool_home(ctx: Ctx, axis: np.ndarray, lever: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """도구를 쥔 시작 자세: 피벗(볼트), 손등 IMU 위치, 손 자세."""
    rng = ctx.rng
    pivot = _workspace_point(rng)
    hint = np.array([-0.6, -0.8, 0.0]) + rng.normal(0.0, 0.3, 3)
    e_r = unit(hint - np.dot(hint, axis) * axis)
    e_t = np.cross(axis, e_r)
    p_home = pivot + lever * e_r + 0.035 * axis
    phi = rng.uniform(-0.6, 0.6)
    R_home = frame_from(axis, -e_t * np.cos(phi) + e_r * np.sin(phi)) @ expmap(rng.normal(0.0, 0.15, 3))[0]
    return pivot, p_home, R_home


def _reach(trk: Track, R1: np.ndarray, p1: np.ndarray, F1=None, A1=None, lo: float = 0.45, hi: float = 0.9) -> None:
    c = trk.ctx
    dist = float(np.linalg.norm(p1 - c.p))
    T = np.clip(c.rng.uniform(lo, hi) * (0.6 + 1.5 * dist) / c.person.speed, 0.3, 1.6)
    via = (c.p + p1) * 0.5 + np.array([0.0, 0.0, 0.02 + 0.08 * dist])
    trk.move(T * 0.5, None, via, F1=np.zeros(5), A1=np.array([0.08, 0.10]))
    trk.move(T * 0.5, R1, p1, F1=F1, A1=A1)


def _rest_area(rng: np.random.Generator) -> Tuple[np.ndarray, np.ndarray]:
    p = REST_P + rng.uniform(-1, 1, 3) * np.array([0.08, 0.10, 0.0])
    yaw = rng.uniform(-0.8, 0.1)
    R = frame_from([0.0, 0.0, 1.0], [np.cos(yaw), np.sin(yaw), 0.0]) @ expmap(rng.normal(0.0, 0.08, 3))[0]
    return R, p


# ───────────────────────── 렌치 계열 (정답 = 렌치) ─────────────────────────

def _stroke_force(F_grip: np.ndarray, phase: np.ndarray) -> np.ndarray:
    """phase 1 = 힘 주는 쪽 (볼트를 돌림), 0.5 = 되돌리기, 0 = 손 뗌."""
    return np.outer(phase, F_grip)


def _back_and_forth(ctx: Ctx, trk: Track, axis: np.ndarray, pivot: np.ndarray, F_grip: np.ndarray, dur: float,
                    amp_deg: Tuple[float, float], freq: Tuple[float, float], effort: float = 0.0,
                    cocon: float = 0.6) -> None:
    """왕복 스트로크 (라쳇 렌치처럼 같은 호를 오가며 돌린다)."""
    rng, ps = ctx.rng, ctx.person
    sign = 1.0 if rng.random() < 0.7 else -1.0   # 조이기가 더 많다
    f0 = rng.uniform(*freq) * ps.speed
    a0 = rng.uniform(*amp_deg)
    w_cap = np.radians(rng.uniform(220.0, 380.0)) * ps.speed   # 이 사람의 스트로크 최고 각속도
    t_done = 0.0
    while t_done < dur:
        A = np.radians(a0 * rng.uniform(0.75, 1.25)) * sign
        T = 1.0 / (f0 * rng.uniform(0.85, 1.15))
        nf = max(40, int(max(T * rng.uniform(0.45, 0.6), 1.875 * abs(A) / w_cap) * FS))
        nb = max(40, int(max(T * FS - nf, 1.875 * abs(A) / (1.3 * w_cap) * FS)))
        th = np.concatenate([A * min_jerk(nf), A - A * min_jerk(nb)])
        ph = np.concatenate([0.85 + 0.15 * np.sin(np.pi * np.linspace(0, 1, nf)), np.full(nb, 0.5)])
        ph *= 1.0 + band_noise(rng, len(ph), 0.5, 8.0, 0.05, taper_s=0.02)
        F = _stroke_force(F_grip, ph)
        Aact = _activation(ps, F, extra_f=effort * ph, cocon=cocon)
        trk.orbit(axis, pivot, th, F, Aact, wrench=True, wobble_deg=rng.uniform(1.0, 3.5))
        dwell = rng.uniform(0.0, 0.08)
        if dwell > 0.02:
            trk.hold(dwell, wrench=True, drift_deg=0.2, drift_cm=0.05)
        t_done += (nf + nb) / FS + dwell


def _one_way(ctx: Ctx, trk: Track, axis: np.ndarray, pivot: np.ndarray, F_grip: np.ndarray, dur: float,
             amp_deg: Tuple[float, float], t_fwd: Tuple[float, float], gap: Tuple[float, float],
             effort: float = 0.0) -> None:
    """한 방향 스트로크 + 손 떼고 공중에서 되돌아와 다시 잡기 (스패너·육각렌치)."""
    rng, ps = ctx.rng, ctx.person
    sign = 1.0 if rng.random() < 0.7 else -1.0
    w_cap = np.radians(rng.uniform(220.0, 380.0)) * ps.speed
    t_done = 0.0
    while t_done < dur:
        R0, p0 = ctx.R.copy(), ctx.p.copy()
        A = np.radians(rng.uniform(*amp_deg)) * sign
        nf = max(60, int(max(rng.uniform(*t_fwd) / ps.speed, 1.875 * abs(A) / w_cap) * FS))
        th = A * min_jerk(nf)
        ph = 0.8 + 0.2 * np.sin(np.pi * np.linspace(0, 1, nf))
        F = _stroke_force(F_grip, ph)
        trk.orbit(axis, pivot, th, F, _activation(ps, F, extra_f=effort, cocon=0.65), wrench=True,
                  wobble_deg=rng.uniform(1.0, 3.0))
        g = rng.uniform(*gap) / ps.speed       # (move 가 거리·각도에 맞춰 필요한 만큼 더 늘린다)
        lift = p0 + axis * rng.uniform(0.015, 0.035) + rng.normal(0.0, 0.006, 3)
        trk.move(g * 0.25, None, None, F1=F_grip * 0.05, A1=np.array([0.1, 0.1]), wrench=True)
        mid_R = R0 @ expmap(logmap(R0.T @ ctx.R) * 0.5)[0]
        trk.move(g * 0.45, mid_R, lift, wrench=True)
        trk.move(g * 0.30, R0 @ expmap(rng.normal(0.0, 0.03, 3))[0], p0 + rng.normal(0.0, 0.004, 3),
                 F1=F_grip * 0.9, A1=_activation(ps, F_grip * 0.9), wrench=True)
        t_done += nf / FS + g


def wrench_ratchet(ctx: Ctx, dur: float) -> Segment:
    """라쳇 렌치: 손잡이 전체를 쥐고 같은 호를 왕복 (0.8~1.5 Hz, 30~70°)."""
    trk = Track(ctx)
    axis = _bolt_axis(ctx.rng)
    pivot, p_home, R_home = _tool_home(ctx, axis, ctx.person.wrench_lever)
    Fg = _grip(ctx.person, (0.75, 0.7, 0.65, 0.5, 0.45), ctx.rng.uniform(0.75, 1.05))
    _reach(trk, R_home, p_home)
    trk.hold(ctx.rng.uniform(0.15, 0.3), F1=Fg * 0.9, A1=_activation(ctx.person, Fg * 0.9))
    _back_and_forth(ctx, trk, axis, pivot, Fg, dur, (25.0, 60.0), (0.6, 1.2), effort=0.08)
    trk.hold(0.2, F1=np.zeros(5), A1=np.array([0.05, 0.04]))
    return trk.segment("wrench_ratchet", "WRENCH", "wrench_power_ratchet")


def wrench_spanner(ctx: Ctx, dur: float) -> Segment:
    """오픈 스패너: 한 방향으로 당기고, 손을 떼 되돌아와 다시 끼운다 (재파지 0.3~0.9 s)."""
    trk = Track(ctx)
    axis = _bolt_axis(ctx.rng)
    pivot, p_home, R_home = _tool_home(ctx, axis, ctx.person.wrench_lever)
    Fg = _grip(ctx.person, (0.8, 0.75, 0.7, 0.55, 0.5), ctx.rng.uniform(0.8, 1.1))
    _reach(trk, R_home, p_home)
    trk.hold(ctx.rng.uniform(0.15, 0.3), F1=Fg * 0.9, A1=_activation(ctx.person, Fg * 0.9))
    _one_way(ctx, trk, axis, pivot, Fg, dur, (35.0, 65.0), (0.6, 1.2), (0.3, 0.9), effort=0.12)
    trk.hold(0.2, F1=np.zeros(5), A1=np.array([0.05, 0.04]))
    return trk.segment("wrench_spanner", "WRENCH", "wrench_slow_spanner")


def wrench_thumb(ctx: Ctx, dur: float) -> Segment:
    """엄지 밀기: 렌치를 검지 중간마디에 걸고 엄지로만 민다 → 손끝 FSR은 엄지 하나만 눌린다."""
    trk = Track(ctx)
    axis = _bolt_axis(ctx.rng)
    lever = ctx.person.wrench_lever * ctx.rng.uniform(0.65, 0.9)
    pivot, p_home, R_home = _tool_home(ctx, axis, lever)
    Fg = _grip(ctx.person, (0.85, 0.0, 0.0, 0.0, 0.0), ctx.rng.uniform(0.8, 1.1))
    _reach(trk, R_home, p_home)
    trk.hold(ctx.rng.uniform(0.15, 0.3), F1=Fg * 0.9, A1=_activation(ctx.person, Fg * 0.9, extra_f=0.15))
    _back_and_forth(ctx, trk, axis, pivot, Fg, dur, (25.0, 55.0), (0.7, 1.2), effort=0.25, cocon=0.7)
    trk.hold(0.2, F1=np.zeros(5), A1=np.array([0.05, 0.04]))
    return trk.segment("wrench_thumb", "WRENCH", "wrench_thumb_push")


def wrench_stiff(ctx: Ctx, dur: float) -> Segment:
    """빡빡한 볼트: 아주 작은 각(6~18°)으로 천천히, 힘은 크게 (떨림 포함)."""
    trk = Track(ctx)
    axis = _bolt_axis(ctx.rng)
    pivot, p_home, R_home = _tool_home(ctx, axis, ctx.person.wrench_lever)
    Fg = _grip(ctx.person, (0.95, 0.9, 0.85, 0.7, 0.6), ctx.rng.uniform(0.95, 1.2))
    _reach(trk, R_home, p_home)
    trk.hold(ctx.rng.uniform(0.15, 0.3), F1=Fg * 0.9, A1=_activation(ctx.person, Fg * 0.9, extra_f=0.2))
    _back_and_forth(ctx, trk, axis, pivot, Fg, dur, (6.0, 18.0), (0.35, 0.7), effort=0.3, cocon=0.8)
    trk.hold(0.2, F1=np.zeros(5), A1=np.array([0.05, 0.04]))
    return trk.segment("wrench_stiff", "WRENCH", "wrench_stiff")


def allen_key(ctx: Ctx, dur: float) -> Segment:
    """육각렌치(IKEA): 긴 쪽을 쥐고 50~120° 돌린 뒤 빼서 다시 끼운다. 반경이 렌치보다 짧다."""
    trk = Track(ctx)
    axis = _bolt_axis(ctx.rng)
    pivot, p_home, R_home = _tool_home(ctx, axis, ctx.person.allen_lever)
    Fg = _grip(ctx.person, (0.6, 0.6, 0.45, 0.2, 0.1), ctx.rng.uniform(0.6, 1.0))
    _reach(trk, R_home, p_home)
    trk.hold(ctx.rng.uniform(0.15, 0.3), F1=Fg * 0.9, A1=_activation(ctx.person, Fg * 0.9))
    _one_way(ctx, trk, axis, pivot, Fg, dur, (40.0, 100.0), (0.4, 0.8), (0.25, 0.5), effort=0.05)
    trk.hold(0.2, F1=np.zeros(5), A1=np.array([0.05, 0.04]))
    return trk.segment("allen_key", "WRENCH", "wrench_allen")


# ───────────────────────── 학습에 넣는 다른 동작 ─────────────────────────

def idle_rest(ctx: Ctx, dur: float) -> Segment:
    """쉬기: 손을 책상에 올려 둔다. 가끔 손끝이 책상에 살짝 닿는다."""
    trk = Track(ctx)
    R1, p1 = _rest_area(ctx.rng)
    F_rest = np.zeros(5)
    if ctx.rng.random() < 0.3:
        F_rest[ctx.rng.choice(5, size=ctx.rng.integers(1, 3), replace=False)] = ctx.rng.uniform(0.2, 0.8)
    _reach(trk, R1, p1, F1=F_rest, A1=np.array([0.03, 0.02]))
    trk.hold(max(0.3, dur), drift_deg=0.6, drift_cm=0.15)
    return trk.segment("idle_rest", "IDLE", "idle_rest")


def hold_still(ctx: Ctx, dur: float) -> Segment:
    """판 잡고 버티기: 손가락 전체로 쥐고 가만히, 가끔 살짝 고쳐 잡는다."""
    trk = Track(ctx)
    rng = ctx.rng
    p1 = _workspace_point(rng) + np.array([0.0, 0.05, 0.08])
    R1 = frame_from(unit([rng.normal(0, 0.3), 0.3 + rng.normal(0, 0.3), 1.0]), [1.0, 0.0, 0.0]) @ expmap(rng.normal(0, 0.2, 3))[0]
    Fg = _grip(ctx.person, (0.6, 0.5, 0.5, 0.4, 0.35), rng.uniform(0.6, 1.1))
    _reach(trk, R1, p1)
    trk.hold(0.25, F1=Fg, A1=_activation(ctx.person, Fg, extra_f=0.05))
    t = 0.0
    while t < dur:
        h = rng.uniform(2.0, 5.0)
        trk.hold(h, drift_deg=rng.uniform(0.8, 2.5), drift_cm=rng.uniform(0.2, 0.7))
        if rng.random() < 0.6:
            adj = ctx.R @ expmap(unit(rng.normal(size=3)) * np.radians(rng.uniform(4.0, 14.0)))[0]
            trk.move(rng.uniform(0.4, 0.7), adj, ctx.p + rng.normal(0, 0.01, 3))
        t += h + 0.5
    trk.hold(0.2, F1=np.zeros(5), A1=np.array([0.05, 0.04]))
    return trk.segment("hold_still", "GRIP_STILL", "grip_hold")


def press_dowel(ctx: Ctx, dur: float) -> Segment:
    """목심(다보)·나사 누르기: 검지(가끔 엄지) 하나로 세게 누른다."""
    trk = Track(ctx)
    rng = ctx.rng
    finger = 1 if rng.random() < 0.7 else 0
    p1 = _workspace_point(rng)
    R1 = frame_from([0.1, 0.0, 1.0], [0.8, -0.6, -0.3]) @ expmap(rng.normal(0, 0.12, 3))[0]
    _reach(trk, R1, p1)
    t = 0.0
    while t < dur:
        F = np.zeros(5)
        F[finger] = rng.uniform(8.0, 25.0)
        A = _activation(ctx.person, F * 2.0, extra_f=0.1)
        trk.hold(0.15, F1=F, A1=A)
        h = rng.uniform(0.5, 1.3)
        trk.hold(h, drift_deg=0.5, drift_cm=0.1)
        trk.hold(0.15, F1=np.zeros(5), A1=np.array([0.06, 0.05]))
        step = np.array([rng.uniform(-0.06, 0.06), rng.uniform(-0.08, 0.08), 0.0])
        trk.move(rng.uniform(0.35, 0.6), None, ctx.p + step)
        t += 0.3 + h + 0.5
    return trk.segment("press_dowel", "GRIP_STILL", "grip_press")


def wave_gesture(ctx: Ctx, dur: float) -> Segment:
    """빈손으로 손짓·흔들기 (3D로 마구)."""
    trk = Track(ctx)
    rng = ctx.rng
    center = np.array([0.30, -0.15, TABLE_Z + 0.25]) + rng.normal(0, 0.04, 3)
    R1 = frame_from(unit([-0.5, 0.0, 0.8]), [0.3, -0.2, 0.9]) @ expmap(rng.normal(0, 0.2, 3))[0]
    _reach(trk, R1, center, A1=np.array([0.12, 0.15]))
    n = int(dur * FS)
    rv = np.stack([band_noise(rng, n, 0.3, 1.6, np.radians(rng.uniform(8.0, 18.0))) for _ in range(3)], axis=1)
    dp = np.stack([band_noise(rng, n, 0.3, 2.0, rng.uniform(0.03, 0.07)) for _ in range(3)], axis=1)
    R = ctx.R @ expmap(rv)
    p = ctx.p + dp
    A = np.tile([0.12, 0.16], (n, 1)) + np.abs(band_noise(rng, n, 0.5, 3.0, 0.05))[:, None]
    trk._push(R, p, np.zeros((n, 5)), A, False)
    return trk.segment("wave_gesture", "WAVE_EMPTY", "wave_empty")


def wave_hello(ctx: Ctx, dur: float) -> Segment:
    """'안녕' 손 흔들기: 손을 세우고 손목을 좌우로 (거의 한 축 회전, 2~3 Hz)."""
    trk = Track(ctx)
    rng = ctx.rng
    p1 = np.array([0.25, -0.25, TABLE_Z + 0.35]) + rng.normal(0, 0.03, 3)
    R1 = frame_from(unit([-1.0, 0.2, 0.0]), [0.0, 0.0, 1.0])
    _reach(trk, R1, p1, A1=np.array([0.1, 0.18]))
    n = int(dur * FS)
    f = rng.uniform(1.5, 2.5)
    amp = np.radians(rng.uniform(15.0, 30.0))
    env = np.minimum(1.0, np.minimum(np.arange(n), n - 1 - np.arange(n)) / (0.25 * FS))
    th = amp * env * np.sin(2 * np.pi * f * np.arange(n) / FS)
    wrist = ctx.p - 0.08 * ctx.R[:, 0]
    trk.orbit(ctx.R[:, 2], wrist, th, np.zeros((n, 5)), np.tile([0.12, 0.2], (n, 1)), False, wobble_deg=3.0)
    return trk.segment("wave_hello", "WAVE_EMPTY", "wave_hello")


def screwdriver(ctx: Ctx, dur: float) -> Segment:
    """드라이버: 팔뚝 축으로 비틀기 (엎침·뒤침). 축이 손 속을 지나서 회전 반경이 2~4 cm뿐이다."""
    trk = Track(ctx)
    rng, ps = ctx.rng, ctx.person
    if rng.random() < 0.5:
        e_a = unit([rng.normal(0, 0.15), rng.normal(0, 0.15), -1.0])           # 위에서 아래로
    else:
        ang = rng.uniform(-0.6, 0.6)
        e_a = unit([np.cos(ang), np.sin(ang), rng.normal(0, 0.15)])            # 옆판에
    tip = _workspace_point(rng)
    handle = tip - e_a * rng.uniform(0.12, 0.18)
    z_dir = unit(np.cross(e_a, rng.normal(size=3)))
    p_home = handle + z_dir * ps.driver_offset
    R_home = frame_from(z_dir, e_a)
    Fg = _grip(ps, (0.55, 0.55, 0.55, 0.45, 0.4), rng.uniform(0.7, 1.05))
    _reach(trk, R_home, p_home)
    trk.hold(0.2, F1=Fg, A1=_activation(ps, Fg, extra_f=0.1))
    sign = 1.0 if rng.random() < 0.75 else -1.0
    f0 = rng.uniform(0.9, 1.6) * ps.speed
    w_cap = np.radians(rng.uniform(250.0, 420.0)) * ps.speed
    t = 0.0
    while t < dur:
        A = np.radians(rng.uniform(45.0, 90.0)) * sign
        T = 1.0 / (f0 * rng.uniform(0.85, 1.15))
        nf = max(40, int(max(T * rng.uniform(0.5, 0.6), 1.875 * abs(A) / w_cap) * FS))
        nb = max(40, int(max(T * FS - nf, 1.875 * abs(A) / w_cap * FS)))
        th = np.concatenate([A * min_jerk(nf), A - A * min_jerk(nb)])
        ph = np.concatenate([np.full(nf, 1.0), np.full(nb, 0.45)])
        F = np.outer(ph, Fg)
        trk.orbit(e_a, handle, th, F, _activation(ps, F, extra_f=0.15 * ph, cocon=0.6), False,
                  wobble_deg=rng.uniform(1.0, 3.0))
        t += (nf + nb) / FS
    trk.hold(0.2, F1=np.zeros(5), A1=np.array([0.05, 0.04]))
    return trk.segment("screwdriver", "OTHER_TOOL", "other_screwdriver")


def hammer(ctx: Ctx, dur: float) -> Segment:
    """고무망치로 목심 두드리기: 팔꿈치 축 스윙 + 내려칠 때 충격(큰 가속 + 고주파 떨림)."""
    trk = Track(ctx)
    rng, ps = ctx.rng, ctx.person
    p_home = _workspace_point(rng) + np.array([-0.05, 0.0, 0.10])
    fwd = unit([0.9, -0.3, -0.2])
    R_home = frame_from(unit(np.cross(fwd, [0.0, 0.0, 1.0])) * -1.0, fwd) @ expmap(rng.normal(0, 0.1, 3))[0]
    Fg = _grip(ps, (0.7, 0.65, 0.65, 0.55, 0.5), rng.uniform(0.7, 1.0))
    _reach(trk, R_home, p_home)
    trk.hold(0.2, F1=Fg, A1=_activation(ps, Fg, extra_f=0.1))
    L = rng.uniform(0.28, 0.36)
    elbow = ctx.p - L * ctx.R[:, 0]
    axis = unit(np.cross(ctx.R[:, 0], [0.0, 0.0, 1.0]))
    f0 = rng.uniform(1.0, 2.0) * ps.speed
    t = 0.0
    while t < dur:
        Aup = np.radians(rng.uniform(18.0, 38.0))
        T = 1.0 / (f0 * rng.uniform(0.85, 1.15))
        nu = int(T * 0.45 * FS)
        nd = int(T * 0.22 * FS)
        ns = 12
        th_up = -Aup * min_jerk(nu)
        th_dn = -Aup * np.cos(0.5 * np.pi * np.linspace(0, 1, nd))
        v = (th_dn[-1] - th_dn[-2]) * FS
        ts = np.arange(1, ns + 1) / FS
        th_stop = th_dn[-1] + v * ts - v * ts ** 2 / (2 * ns / FS)
        nr = int(T * FS) - nu - nd - ns
        th_rb = th_stop[-1] - np.radians(3.0) * np.sin(np.pi * np.linspace(0, 1, max(nr, 20)))
        th = np.concatenate([th_up, th_dn, th_stop, th_rb])
        F = np.outer(np.full(len(th), 1.0), Fg)
        k = nu + nd + ns
        F[k - ns:k + 30] *= 1.3
        Aact = _activation(ps, F, extra_f=0.1)
        Aact[k - ns:k + 60, 0] = np.clip(Aact[k - ns:k + 60, 0] + 0.25, 0, 1)
        start = trk.n
        trk.orbit(axis, elbow, th, F, Aact, False, wobble_deg=1.5)
        trk.impacts.append((start + k - ns, rng.uniform(3.0, 6.0), rng.uniform(120.0, 300.0), rng.uniform(0.012, 0.03)))
        t += len(th) / FS
    trk.hold(0.2, F1=np.zeros(5), A1=np.array([0.05, 0.04]))
    return trk.segment("hammer", "OTHER_TOOL", "other_hammer")


# ───────────────────────── 학습에 없는 동작 (평가 전용) ─────────────────────────

def reach(ctx: Ctx, dur: float) -> Segment:
    """빈손으로 다른 곳에 손 뻗기."""
    trk = Track(ctx)
    rng = ctx.rng
    p1 = ctx.p + np.array([rng.uniform(-0.2, 0.25), rng.uniform(-0.25, 0.25), rng.uniform(-0.03, 0.15)])
    p1[2] = max(p1[2], TABLE_Z + 0.04)
    R1 = ctx.R @ expmap(unit(rng.normal(size=3)) * np.radians(rng.uniform(10.0, 40.0)))[0]
    _reach(trk, R1, p1)
    trk.hold(max(0.2, dur - 0.8), drift_deg=0.8, drift_cm=0.3)
    return trk.segment("reach", "", "reach")


def pick_place(ctx: Ctx, dur: float) -> Segment:
    """판 들어 옮기기: 쥐고 → 들어서 기울이며 옮기고 → 내려놓기 (한 번 크게 돈다)."""
    trk = Track(ctx)
    rng, ps = ctx.rng, ctx.person
    p1 = _workspace_point(rng) + np.array([-0.05, 0.12, 0.0])
    R1 = frame_from(unit([0.0, 0.4, 1.0]), [0.6, -0.8, 0.0]) @ expmap(rng.normal(0, 0.15, 3))[0]
    Fg = _grip(ps, (0.6, 0.55, 0.55, 0.45, 0.4), rng.uniform(0.6, 1.0))
    _reach(trk, R1, p1)
    trk.hold(0.25, F1=Fg, A1=_activation(ps, Fg, extra_f=0.1))
    tilt = expmap(unit([rng.normal(0, 1), rng.normal(0, 1), 0.2]) * np.radians(rng.uniform(25.0, 80.0)))[0]
    p2 = ctx.p + np.array([rng.uniform(-0.25, 0.1), rng.uniform(-0.35, -0.15), rng.uniform(0.1, 0.25)])
    trk.move(rng.uniform(0.8, 1.5) / ps.speed, ctx.R @ tilt, p2)
    trk.hold(rng.uniform(0.3, 1.0), drift_deg=2.0, drift_cm=0.5)
    trk.move(rng.uniform(0.5, 0.8), None, p2 - np.array([0.0, 0.0, rng.uniform(0.08, 0.18)]))
    trk.hold(0.2, F1=np.zeros(5), A1=np.array([0.05, 0.04]))
    if dur > 3.5:
        trk.hold(dur - 3.5, drift_deg=0.6, drift_cm=0.2)
    return trk.segment("pick_place", "", "pick_place")


def page_flip(ctx: Ctx, dur: float) -> Segment:
    """설명서 넘기기: 집게로 집고 손목을 확 뒤집으며 옆으로 (한 방향 100~160°)."""
    trk = Track(ctx)
    rng = ctx.rng
    p1 = np.array([0.25, 0.05, TABLE_Z + 0.03]) + rng.normal(0, 0.02, 3)
    R1 = frame_from([0.0, 0.0, 1.0], [0.7, 0.7, 0.0])
    _reach(trk, R1, p1)
    t = 0.0
    while t < dur:
        trk.hold(rng.uniform(1.5, 4.0), drift_deg=0.5, drift_cm=0.2)     # 읽기
        Fp = np.zeros(5)
        Fp[0], Fp[1] = rng.uniform(1.5, 3.0), rng.uniform(1.5, 3.0)
        trk.hold(0.15, F1=Fp, A1=np.array([0.1, 0.08]))
        flip = ctx.R @ expmap(np.array([np.radians(rng.uniform(90.0, 150.0)), 0.0, 0.0]))[0]
        trk.move(rng.uniform(0.5, 0.9), flip, ctx.p + np.array([0.0, rng.uniform(0.08, 0.14), 0.04]),
                 F1=Fp, A1=np.array([0.15, 0.12]))
        trk.hold(0.1, F1=np.zeros(5), A1=np.array([0.05, 0.04]))
        trk.move(rng.uniform(0.6, 1.0), R1, p1 + rng.normal(0, 0.01, 3))
        t += 4.0
    return trk.segment("page_flip", "", "page_flip")


def carry_walk(ctx: Ctx, dur: float) -> Segment:
    """무거운 가방·부품 상자를 들고 걷기: 발 디딤 충격 + 팔 흔들림 + 강한 쥐기(손가락 마디로 걸어 쥠)."""
    trk = Track(ctx)
    rng, ps = ctx.rng, ctx.person
    heading = rng.uniform(-np.pi, np.pi)
    fwd = np.array([np.cos(heading), np.sin(heading), 0.0])
    side = np.array([-fwd[1], fwd[0], 0.0])
    p_hang = ctx.p + np.array([-0.1, -0.15, 0.0])
    p_hang[2] = 0.95
    R_hang = frame_from(side, [0.0, 0.0, -1.0])
    Fg = _grip(ps, (0.05, 0.3, 0.35, 0.3, 0.25), rng.uniform(0.8, 1.2))
    _reach(trk, R_hang, p_hang, F1=Fg, A1=_activation(ps, Fg, extra_f=0.35, cocon=0.35))
    n = int(dur * FS)
    t = np.arange(n) / FS
    fs = rng.uniform(1.7, 2.0)
    v = rng.uniform(0.8, 1.2)
    ramp = min_jerk(int(0.8 * FS))
    env = np.ones(n)
    k = min(len(ramp), n // 2)
    env[:k] = ramp[:k]
    env[-k:] = ramp[:k][::-1]
    x = np.cumsum(v * env) / FS
    bob = 0.022 * env * np.sin(2 * np.pi * fs * t)
    sway = 0.015 * env * np.sin(np.pi * fs * t)
    heel = np.zeros(n)
    for ts in np.arange(0.5, dur - 0.5, 1.0 / fs):
        heel -= rng.uniform(0.1, 0.25) * 1e-3 * np.exp(-0.5 * ((t - ts) / 0.008) ** 2)
    body = np.outer(x, fwd) + np.outer(bob + heel, [0.0, 0.0, 1.0]) + np.outer(sway, side)
    swing = np.radians(rng.uniform(4.0, 10.0)) * env * np.sin(np.pi * fs * t + rng.uniform(0, 6.28))
    shoulder = ctx.p + np.array([0.0, 0.0, 0.62])
    rax = rot_axis(side, swing)
    R = rax @ ctx.R
    p = shoulder + np.einsum("nij,j->ni", rax, ctx.p - shoulder) + body
    F = np.tile(Fg, (n, 1)) * (1.0 + band_noise(rng, n, 0.5, 5.0, 0.08)[:, None])
    A = _activation(ps, F, extra_f=0.35, cocon=0.35)
    trk._push(R, p, F, A, False)
    for ts in np.arange(0.5, dur - 0.5, 1.0 / fs):
        trk.impacts.append((trk.n - n + int(ts * FS), rng.uniform(0.3, 0.8), rng.uniform(40.0, 90.0), 0.02))
    trk.move(0.6, None, ctx.p + np.array([0.0, 0.0, -0.1]), F1=np.zeros(5), A1=np.array([0.05, 0.04]))
    return trk.segment("carry_walk", "", "carry_walk")


def phone_tap(ctx: Ctx, dur: float) -> Segment:
    """휴대폰 두드리기: 검지로 짧게 톡톡."""
    trk = Track(ctx)
    rng = ctx.rng
    p1 = np.array([0.22, -0.30, TABLE_Z + 0.06]) + rng.normal(0, 0.02, 3)
    R1 = frame_from([0.0, 0.0, 1.0], [0.8, 0.4, -0.3])
    _reach(trk, R1, p1)
    t = 0.0
    while t < dur:
        for _ in range(rng.integers(3, 9)):
            F = np.zeros(5)
            F[1] = rng.uniform(1.0, 3.0)
            trk.hold(0.04, F1=F, A1=np.array([0.1, 0.08]), drift_deg=0.0, drift_cm=0.0)
            trk.hold(rng.uniform(0.03, 0.08), drift_deg=0.1, drift_cm=0.02)
            trk.hold(0.04, F1=np.zeros(5), A1=np.array([0.06, 0.05]), drift_deg=0.0, drift_cm=0.0)
            trk.move(rng.uniform(0.08, 0.25), None, ctx.p + rng.normal(0, 0.01, 3))
        trk.hold(rng.uniform(0.5, 1.5), drift_deg=0.4, drift_cm=0.1)
        t += 2.5
    return trk.segment("phone_tap", "", "phone_tap")


def bottle_cap(ctx: Ctx, dur: float) -> Segment:
    """페트병 뚜껑 열기: 뚜껑 축(수직) 둘레로 비틀고, 놓고, 다시 잡기."""
    trk = Track(ctx)
    rng, ps = ctx.rng, ctx.person
    cap = np.array([0.35, -0.35, TABLE_Z + 0.22]) + rng.normal(0, 0.02, 3)
    axis = unit([0.0, 0.0, 1.0] + rng.normal(0, 0.1, 3))
    off = unit(np.cross(axis, rng.normal(size=3))) * rng.uniform(0.02, 0.05)
    p_home = cap + off + axis * 0.04
    R_home = frame_from(axis, unit(np.cross(axis, off)))
    Fg = _grip(ps, (0.55, 0.5, 0.45, 0.1, 0.0), rng.uniform(0.6, 1.0))
    _reach(trk, R_home, p_home)
    trk.hold(0.2, F1=Fg, A1=_activation(ps, Fg))
    _one_way(ctx, trk, axis, cap, Fg, dur, (45.0, 90.0), (0.3, 0.5), (0.25, 0.45))
    W = trk.W
    for i in range(len(W)):
        W[i][:] = False
    trk.hold(0.2, F1=np.zeros(5), A1=np.array([0.05, 0.04]))
    return trk.segment("bottle_cap", "", "bottle_cap")


def door_knob(ctx: Ctx, dur: float) -> Segment:
    """문고리 돌려 당기기: 한 번 비틀고 잡아당긴다."""
    trk = Track(ctx)
    rng, ps = ctx.rng, ctx.person
    knob = np.array([0.55, -0.40, TABLE_Z + 0.20]) + rng.normal(0, 0.02, 3)
    axis = unit([-1.0, 0.0, 0.0] + rng.normal(0, 0.1, 3))
    off = unit(np.cross(axis, [0.0, 0.0, 1.0])) * rng.uniform(0.04, 0.07)
    p_home = knob + off
    R_home = frame_from(axis, [0.0, 0.0, 1.0])
    Fg = _grip(ps, (0.6, 0.55, 0.5, 0.45, 0.4), rng.uniform(0.6, 1.0))
    _reach(trk, R_home, p_home)
    trk.hold(0.2, F1=Fg, A1=_activation(ps, Fg))
    n = int(rng.uniform(0.35, 0.5) * FS)
    th = np.radians(rng.uniform(70.0, 90.0)) * min_jerk(n)
    F = np.tile(Fg, (n, 1))
    trk.orbit(axis, knob, th, F, _activation(ps, F, extra_f=0.1), False)
    trk.hold(0.3)
    trk.move(rng.uniform(0.7, 1.0), None, ctx.p - axis * -0.25)
    trk.hold(0.2, F1=np.zeros(5), A1=np.array([0.05, 0.04]))
    if dur > 2.5:
        trk.hold(dur - 2.5)
    return trk.segment("door_knob", "", "door_knob")


# ───────────────────────── 목록 ─────────────────────────

@dataclass(frozen=True)
class ActionInfo:
    fn: Callable[[Ctx, float], Segment]
    name_ko: str
    is_wrench: bool
    in_training: bool


ACTIONS: Dict[str, ActionInfo] = {
    "wrench_ratchet": ActionInfo(wrench_ratchet, "렌치 왕복 (라쳇)", True, True),
    "wrench_spanner": ActionInfo(wrench_spanner, "스패너 (한 방향 + 재파지)", True, True),
    "wrench_thumb": ActionInfo(wrench_thumb, "엄지 밀기 렌치", True, True),
    "wrench_stiff": ActionInfo(wrench_stiff, "빡빡한 볼트 (작은 각)", True, False),
    "allen_key": ActionInfo(allen_key, "육각렌치 (IKEA)", True, True),
    "idle_rest": ActionInfo(idle_rest, "쉬기", False, True),
    "hold_still": ActionInfo(hold_still, "판 잡고 버티기", False, True),
    "press_dowel": ActionInfo(press_dowel, "목심·나사 누르기", False, True),
    "wave_gesture": ActionInfo(wave_gesture, "빈손 손짓", False, True),
    "wave_hello": ActionInfo(wave_hello, "안녕 손 흔들기", False, True),
    "screwdriver": ActionInfo(screwdriver, "드라이버 돌리기", False, True),
    "hammer": ActionInfo(hammer, "고무망치 두드리기", False, True),
    "reach": ActionInfo(reach, "손 뻗기", False, False),
    "pick_place": ActionInfo(pick_place, "판 들어 옮기기", False, False),
    "page_flip": ActionInfo(page_flip, "설명서 넘기기", False, False),
    "carry_walk": ActionInfo(carry_walk, "가방 들고 걷기", False, False),
    "phone_tap": ActionInfo(phone_tap, "휴대폰 두드리기", False, False),
    "bottle_cap": ActionInfo(bottle_cap, "페트병 뚜껑 열기", False, False),
    "door_knob": ActionInfo(door_knob, "문고리 돌리기", False, False),
}


def perform(ctx: Ctx, action: str, dur: float) -> Segment:
    return ACTIONS[action].fn(ctx, dur)
