"""긴 창(1.5 s) 회전 특징: "한 축으로, 충분히, 왕복하며 돌았나"를 숫자로 만든다.

v2 (8개)
  - 자이로 3축의 2차 모멘트로 주 회전축 u1 을 찾고 (볼트가 기울어 있어도, 장갑이 틀어져도 같은 값)
    r_uni(한 축 비율), θ(누적각), E_rot(0.33~3 Hz 리듬 비율), 방향 전환 수를 구한다.
  - acc_dyn_rms 는 "가속도 − 창 평균" 이다. 손이 돌면 중력 방향도 손에 대해 돌기 때문에
    렌치처럼 손이 기울며 도는 동작은 실제 움직임이 작아도 이 값이 커진다 (중력 섞임).

v3 추가 (KinematicsConfig.extended = True)
  - 자이로를 적분해 창 안의 자세 변화를 알고, 중력을 그 자세에 맞춰 빼서 "순수 가속도"를 얻는다.
  - 손이 한 축을 중심으로 도는 강체라면 순수 가속도 = α×r + ω×(ω×r) 이다 (r = 축에서 IMU 까지).
    최소제곱으로 r 을 풀면 회전 반경이 나온다.
      렌치 10~25 cm · 육각렌치 7~12 cm · 드라이버 2~4 cm · 뚜껑/문고리 4~7 cm · 걷기는 모델이 안 맞음
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Dict, Sequence, Tuple

import numpy as np

from ..config import KinematicsConfig

G = 9.80665


def eigen_3x3_symmetric(mat: Sequence[Sequence[float]], max_iter: int = 24) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
    """Exact Jacobi eigensolver for a 3x3 real symmetric matrix.

    Returns:
      (lambda1, lambda2, lambda3) sorted descending (clamped >= 0 for PSD covariance),
      and unit principal eigenvector u1 = (ux, uy, uz) corresponding to lambda1.
    """
    a = [
        [float(mat[0][0]), float(mat[0][1]), float(mat[0][2])],
        [float(mat[1][0]), float(mat[1][1]), float(mat[1][2])],
        [float(mat[2][0]), float(mat[2][1]), float(mat[2][2])],
    ]
    v = [
        [1.0, 0.0, 0.0],
        [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0],
    ]

    for _ in range(max_iter):
        # Find largest off-diagonal entry among (0,1), (0,2), (1,2)
        p, q = 0, 1
        max_val = abs(a[0][1])
        if abs(a[0][2]) > max_val:
            p, q, max_val = 0, 2, abs(a[0][2])
        if abs(a[1][2]) > max_val:
            p, q, max_val = 1, 2, abs(a[1][2])
        if max_val < 1e-12:
            break

        app, aqq, apq = a[p][p], a[q][q], a[p][q]
        tau = (aqq - app) / (2.0 * apq)
        t = (1.0 / (tau + math.sqrt(1.0 + tau * tau))) if tau >= 0.0 else (-1.0 / (-tau + math.sqrt(1.0 + tau * tau)))
        c = 1.0 / math.sqrt(1.0 + t * t)
        s = t * c

        # Rotate matrix A = J^T A J
        for r in range(3):
            if r != p and r != q:
                arp, arq = a[r][p], a[r][q]
                a[r][p] = a[p][r] = c * arp - s * arq
                a[r][q] = a[q][r] = s * arp + c * arq
        a[p][p] = app - t * apq
        a[q][q] = aqq + t * apq
        a[p][q] = a[q][p] = 0.0

        # Accumulate eigenvectors V = V J
        for r in range(3):
            vrp, vrq = v[r][p], v[r][q]
            v[r][p] = c * vrp - s * vrq
            v[r][q] = s * vrp + c * vrq

    pairs = sorted(
        ((max(0.0, a[i][i]), (v[0][i], v[1][i], v[2][i])) for i in range(3)),
        key=lambda item: item[0],
        reverse=True,
    )
    lambdas = (pairs[0][0], pairs[1][0], pairs[2][0])
    u1 = pairs[0][1]
    norm = math.sqrt(u1[0] * u1[0] + u1[1] * u1[1] + u1[2] * u1[2]) or 1.0
    # Deterministic sign convention: make largest-magnitude component positive
    u1 = (u1[0] / norm, u1[1] / norm, u1[2] / norm)
    dom_comp = max(range(3), key=lambda k: abs(u1[k]))
    if u1[dom_comp] < 0.0:
        u1 = (-u1[0], -u1[1], -u1[2])
    return lambdas, u1


def _hann_weights(n: int) -> Tuple[float, ...]:
    if n <= 1:
        return (1.0,)
    denom = float(n - 1)
    return tuple(0.5 * (1.0 - math.cos(2.0 * math.pi * i / denom)) for i in range(n))


def _dft_power(series: Sequence[float], freq_hz: float, fs_hz: float) -> float:
    re = 0.0
    im = 0.0
    step = 2.0 * math.pi * freq_hz / fs_hz
    for n, x in enumerate(series):
        ang = step * n
        re += x * math.cos(ang)
        im -= x * math.sin(ang)
    return re * re + im * im


def _count_hysteresis_crossings(series: Sequence[float], deadband_dps: float) -> int:
    """Count genuine sign reversals along u1 while ignoring idle gyro noise."""
    state = 0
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


# Cache Hann windows by length to keep 10 Hz inference ultra-fast
_HANN_CACHE: Dict[int, Tuple[float, ...]] = {}


def extract_kinematics_features(
    gyro_series: Sequence[Tuple[float, float, float]],
    acc_series: Sequence[Tuple[float, float, float]],
    fs_hz: float = 100.0,
    cfg: KinematicsConfig | None = None,
    grip_series: Sequence[float] | None = None,
) -> Dict[str, float]:
    """긴 창 회전 특징. grip_series(프레임마다 1 = 쥐고 있음)를 주면 v3 의 '쥔 채로 돈 각도'도 계산."""
    cfg = cfg or KinematicsConfig()
    n = len(gyro_series)
    if n == 0:
        empty = {k: 0.0 for k in ("gyro_rms", "gyro_dom_rms", "r_uni", "theta_deg", "e_rot", "zc_omega", "acc_dyn_rms", "gar")}
        if cfg.extended:
            empty.update({"lin_acc_rms": 0.0, "gar_lin": 0.0, "lever_cm": 0.0, "lever_fit": 0.0,
                          "theta_grip": 0.0, "grip_frac": 0.0})
        return empty

    # 1. Recency-weighted second-moment matrix E_w[w w^T] around 0:
    #    - Preserves full 1.50 s memory during slow spanner turns / brief re-grip dips
    #    - Locks onto a new bolt axis ~2x faster right after chaotic empty-hand motion
    sxx = sxy = sxz = syy = syz = szz = 0.0
    w_sum = 0.0
    denom = float(max(n - 1, 1))
    for i, (gx, gy, gz) in enumerate(gyro_series):
        t_rel = i / denom
        wt = 0.20 + 0.80 * (t_rel * t_rel)
        w_sum += wt
        sxx += wt * gx * gx
        sxy += wt * gx * gy
        sxz += wt * gx * gz
        syy += wt * gy * gy
        syz += wt * gy * gz
        szz += wt * gz * gz
    inv_w = 1.0 / w_sum
    inv_n = 1.0 / n
    cov = (
        (sxx * inv_w, sxy * inv_w, sxz * inv_w),
        (sxy * inv_w, syy * inv_w, syz * inv_w),
        (sxz * inv_w, syz * inv_w, szz * inv_w),
    )

    (l1, l2, l3), u1 = eigen_3x3_symmetric(cov)
    total_var = l1 + l2 + l3
    r_uni = (l1 / total_var) if total_var > 1e-6 else 0.0

    # 2. Project 3D angular velocity onto instantaneous principal rotation axis u1
    ux, uy, uz = u1
    omega_par = [gx * ux + gy * uy + gz * uz for gx, gy, gz in gyro_series]
    gyro_rms = math.sqrt(sum(gx * gx + gy * gy + gz * gz for gx, gy, gz in gyro_series) * inv_n)
    gyro_dom_rms = math.sqrt(sum(v * v for v in omega_par) * inv_n)

    dt = 1.0 / fs_hz
    theta_deg = sum(abs(v) for v in omega_par) * dt
    zc_omega = float(_count_hysteresis_crossings(omega_par, cfg.zc_deadband_dps))

    # 3. Hann-windowed spectral band energy ratio E_rot = P(0.33-3.0 Hz) / P(0.33-15.0 Hz)
    if gyro_dom_rms < cfg.min_gyro_rms_dps:
        e_rot = 0.0
    else:
        hann = _HANN_CACHE.get(n)
        if hann is None:
            hann = _hann_weights(n)
            _HANN_CACHE[n] = hann
        mean_w = sum(omega_par) * inv_n
        windowed = [(v - mean_w) * w for v, w in zip(omega_par, hann)]

        df = 1.0 / 3.0  # 0.333 Hz step matches 1.50 s fundamental (0.667 Hz) cleanly
        f_rot_lo, f_rot_hi = cfg.rot_band_hz
        f_tot_lo, f_tot_hi = cfg.total_band_hz

        p_rot = 0.0
        p_tot = 0.0
        k = 1
        while True:
            freq = k * df
            if freq > f_tot_hi + 1e-6:
                break
            if freq >= f_tot_lo - 1e-6:
                pwr = _dft_power(windowed, freq, fs_hz)
                p_tot += pwr
                if f_rot_lo - 1e-6 <= freq <= f_rot_hi + 1e-6:
                    p_rot += pwr
            k += 1
        e_rot = p_rot / (p_tot + 1e-12)

    # 4. Gravity-removed dynamic linear acceleration RMS & Gyro-to-Accel Ratio (GAR)
    n_a = len(acc_series)
    if n_a > 0:
        inv_na = 1.0 / n_a
        ax_m = sum(a[0] for a in acc_series) * inv_na
        ay_m = sum(a[1] for a in acc_series) * inv_na
        az_m = sum(a[2] for a in acc_series) * inv_na
        acc_dyn_sq = 0.0
        for ax, ay, az in acc_series:
            dx = ax - ax_m
            dy = ay - ay_m
            dz = az - az_m
            acc_dyn_sq += dx * dx + dy * dy + dz * dz
        acc_dyn_rms = math.sqrt(acc_dyn_sq * inv_na)
    else:
        acc_dyn_rms = 0.0

    gar = gyro_dom_rms / (acc_dyn_rms + cfg.gar_accel_eps_g)

    out = {
        "gyro_rms": gyro_rms,
        "gyro_dom_rms": gyro_dom_rms,
        "r_uni": r_uni,
        "theta_deg": theta_deg,
        "e_rot": e_rot,
        "zc_omega": zc_omega,
        "acc_dyn_rms": acc_dyn_rms,
        "gar": gar,
    }
    if cfg.extended:
        out.update(extract_lever_features(gyro_series, acc_series, fs_hz, u1, gyro_dom_rms, cfg))
        g = list(grip_series or [])[-n:]
        g = [0.0] * (n - len(g)) + g                       # 앞이 비면 '안 쥠'
        out["theta_grip"] = sum(abs(v) * w for v, w in zip(omega_par, g)) * dt
        out["grip_frac"] = sum(g) / n
    return out


# ───────────────────────── v3: 중력 보정 + 회전 반경 ─────────────────────────

@lru_cache(maxsize=8)
def _lowpass(cut_hz: float, fs_hz: float):
    from scipy.signal import butter
    return butter(2, cut_hz / (fs_hz / 2.0))


def _skew(v: np.ndarray) -> np.ndarray:
    """(N,3) → (N,3,3) 외적 행렬 [v]×."""
    z = np.zeros(len(v))
    return np.stack([
        np.stack([z, -v[:, 2], v[:, 1]], axis=-1),
        np.stack([v[:, 2], z, -v[:, 0]], axis=-1),
        np.stack([-v[:, 1], v[:, 0], z], axis=-1),
    ], axis=1)


def _relative_orientation(w: np.ndarray, dt: float) -> np.ndarray:
    """자이로(rad/s, 몸 좌표)를 적분해 R_rel[k] (k 시점 몸 좌표 → 창 첫 시점 몸 좌표)."""
    rv = w * dt
    ang = np.linalg.norm(rv, axis=1)
    k = np.where(ang[:, None] > 1e-12, rv / np.maximum(ang, 1e-12)[:, None], 0.0)
    K = _skew(k)
    s, c = np.sin(ang)[:, None, None], np.cos(ang)[:, None, None]
    step = np.eye(3)[None] + s * K + (1.0 - c) * (K @ K)      # Rodrigues
    R = np.empty_like(step)
    acc = np.eye(3)
    for i in range(len(step)):
        R[i] = acc
        acc = acc @ step[i]
    return R


def extract_lever_features(
    gyro_series: Sequence[Tuple[float, float, float]],
    acc_series: Sequence[Tuple[float, float, float]],
    fs_hz: float,
    u1: Tuple[float, float, float],
    gyro_dom_rms: float,
    cfg: KinematicsConfig,
) -> Dict[str, float]:
    """중력 뺀 순수 가속도와 회전 반경.

    1) 자이로를 적분해 창 안의 자세 변화 R_rel 을 구한다 (1.5초면 자이로 드리프트 1° 미만).
    2) 가속도계 값(비력 f)을 창 첫 시점 좌표로 돌려 놓으면 중력은 "상수"가 된다.
       → 적분 V(t) = ∫R_rel·f dt = 손의 속도 − g0·t  (중력은 시간에 비례하는 직선)
    3) 손이 축을 중심으로 도는 강체라면 속도 = R_rel·(ω × r).  그래서
          V(t) ≈ R_rel(t)·[ω(t)]×·r + c + d·t
       를 최소제곱으로 풀면 r (축에서 IMU 까지의 벡터) 가 나온다. c, d 가 처음 속도와 중력을 흡수한다.
       가속도 대신 속도로 맞추는 이유: 손이 도구 위에서 살짝 흔들리는 것(2~4 Hz)에 훨씬 덜 민감하다.
    4) 축 방향 성분은 원리상 안 보이므로 작은 릿지로 묶고, 축에 수직인 거리만 회전 반경으로 쓴다.
       lever_fit = "직선(c + d·t)만으로는 설명 안 되던 속도 변화" 중 강체 회전이 설명하는 비율.
    """
    n = min(len(gyro_series), len(acc_series))
    if n < 20:
        return {"lin_acc_rms": 0.0, "gar_lin": 0.0, "lever_cm": 0.0, "lever_fit": 0.0}
    dt = 1.0 / fs_hz
    w = np.radians(np.asarray(gyro_series[-n:], dtype=float))
    f = np.asarray(acc_series[-n:], dtype=float) * G

    R = _relative_orientation(w, dt)
    f0 = np.einsum("kij,kj->ki", R, f)                     # 창 첫 시점 좌표: 중력이 상수
    a0 = f0 - f0.mean(axis=0)                              # 왕복 동작은 평균 가속도 ≈ 0 → 평균이 곧 중력
    lin_acc_rms = float(np.sqrt(np.mean(np.sum(a0 * a0, axis=1)))) / G
    gar_lin = gyro_dom_rms / (lin_acc_rms + cfg.gar_accel_eps_g)
    out = {"lin_acc_rms": lin_acc_rms, "gar_lin": gar_lin, "lever_cm": 0.0, "lever_fit": 0.0}
    if gyro_dom_rms < cfg.lever_min_gyro_dps:
        return out

    from scipy.signal import filtfilt
    b_lp, a_lp = _lowpass(cfg.lever_smooth_hz, fs_hz)
    ws = filtfilt(b_lp, a_lp, w, axis=0)                   # 손 흔들림·떨림을 덜어낸 각속도
    V = np.cumsum(f0, axis=0) * dt
    t = np.arange(n) * dt
    eye = np.broadcast_to(np.eye(3), (n, 3, 3))
    poly = np.concatenate([eye, eye * t[:, None, None]], axis=2)           # c + d·t
    rot = np.einsum("kij,kjl->kil", R, _skew(ws))                          # R_rel·[ω]×
    A = np.concatenate([rot, poly], axis=2).reshape(3 * n, 9)
    P = poly.reshape(3 * n, 6)
    y = V.reshape(3 * n)

    resid_poly = y - P @ np.linalg.lstsq(P, y, rcond=None)[0]
    AtA = A.T @ A
    AtA[:3, :3] += (1e-3 * np.trace(AtA[:3, :3]) / 3.0 + 1e-12) * np.eye(3)
    x = np.linalg.solve(AtA, A.T @ y)
    resid = y - A @ x
    u = np.asarray(u1, dtype=float)
    r_perp = x[:3] - float(x[:3] @ u) * u
    out["lever_cm"] = float(np.linalg.norm(r_perp)) * 100.0
    out["lever_fit"] = max(0.0, min(1.0, 1.0 - float(resid @ resid) / (float(resid_poly @ resid_poly) + 1e-12)))
    return out
