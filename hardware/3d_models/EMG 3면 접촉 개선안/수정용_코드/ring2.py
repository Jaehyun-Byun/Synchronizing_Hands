"""-2 시리즈 링: V5 와 같은 자리 6개 + 새 다리 6개, 4가지 크기, 새끼 쪽 맞춤 패드, 팔꿈치 자.
링 좌표: z = 팔 길이 (0 = 손목 쪽, 바닥), 각도 th: 180 = EMG1(손바닥 쪽), 90 = 엄지 쪽, 0 = EMG2(손등 쪽), 270 = 새끼 쪽
"""
import sys
from pathlib import Path
import numpy as np
from scipy.interpolate import CubicSpline
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import manifold3d as mf                                    # noqa: E402
import common as c, design1 as d1, m3mf                    # noqa: E402
from common import box, prism, prism_x, prism_y, union     # noqa: E402

SIZES = {"S": -6.0, "M": -3.0, "L": 0.0, "XL": 4.0}         # 자리를 옮기는 거리 mm (L = V5 크기). 1.5 N 이 되는 팔 둘레가 약 19, 21, 23, 25.5 cm
THICK = {-6.0: 2.0, -3.0: 2.0, 0.0: 2.0, 4.0: 2.2}         # 다리 두께 (V5 는 2.0). 큰 링은 다리가 길어 물러지므로 조금 두껍게
SILL, Z_ARCH, Z_LINK = 1.6, 17.5, 27.5                     # 바닥 띠, 아치 꼭대기, 다리 윗끝
APEX = 7.6                                                 # 다리가 바깥으로 불룩한 높이


def rot2(p, deg):
    a = np.radians(deg); p = np.asarray(p, float)
    return np.stack([p[..., 0] * np.cos(a) - p[..., 1] * np.sin(a), p[..., 0] * np.sin(a) + p[..., 1] * np.cos(a)], -1)


def center_line(kind, dR):
    """다리 가운데 선 (다리 기준: x 바깥, y 둘레). kind 'E' = EMG(-30도) -> FSR(+30도), 'F' = FSR -> FSR. -> (점들, 길이 좌표)"""
    a_s = (39.05, 17.45) if kind == "E" else (39.0, 12.5)  # 왼쪽 자리의 끝면
    b_s = (39.0, -12.5)
    lead = 1.2                                             # 자리 안으로 파고드는 길이
    A = rot2([(a_s[0] + dR, a_s[1] - lead), (a_s[0] + dR, a_s[1])], -30)
    B = rot2([(b_s[0] + dR, b_s[1]), (b_s[0] + dR, b_s[1] + lead)], 30)
    g = (B[0, 1] - A[1, 1]) / 2; mid = (A[1] + B[0]) / 2
    top = max(A[1, 0], B[0, 0]) + APEX
    f = 0.60
    P = np.array([A[0], A[1], (A[1, 0] + 0.52 * (top - A[1, 0]), mid[1] - f * g), (top, mid[1]), (B[0, 0] + 0.52 * (top - B[0, 0]), mid[1] + f * g), B[0], B[1]])
    t = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    cs = CubicSpline(t, P); u = np.linspace(0, t[-1], 400); Q = cs(u); s = np.r_[0, np.cumsum(np.hypot(*np.diff(Q, axis=0).T))]
    return Q, s, lead


def link(kind, dR):
    """평평한 띠(길이 x 높이)에 창을 뚫고 가운데 선을 따라 휨. 창 윗변이 45도라 서포트가 필요 없음."""
    Q, s, lead = center_line(kind, dR); L = s[-1]; T = THICK[dR]
    plate = mf.CrossSection([[(0, 0), (L, 0), (L, Z_LINK), (0, Z_LINK)]])
    e0 = lead + (4.4 if kind == "E" else 1.6); e1 = L - lead - 1.6
    m = (e0 + e1) / 2; w = (e1 - e0) / 2; zs = max(SILL + 0.4, Z_ARCH - w)
    w = min(w, Z_ARCH - zs)
    win = [(m - w, SILL), (m + w, SILL), (m + w, zs), (m, Z_ARCH), (m - w, zs)]
    plate -= mf.CrossSection([win])
    if kind == "E":                                        # 아래 고무줄 고리가 갈고리 바깥으로 돌아 나갈 틈
        plate -= mf.CrossSection([[(lead - 0.05, 9.4), (lead + 2.4, 9.4), (lead + 2.4, 15.6), (lead - 0.05, 18.0)]])
    b = mf.Manifold.extrude(plate, T).refine_to_length(0.8)
    X = CubicSpline(s, Q); dX = X.derivative()

    def warp(v):
        p = X(np.clip(v[:, 0], 0, L)); d = dX(np.clip(v[:, 0], 0, L)); d /= np.linalg.norm(d, axis=1)[:, None]
        n = np.stack([d[:, 1], -d[:, 0]], 1); q = p + n * (v[:, 2] - T / 2)[:, None]
        return np.column_stack([q, v[:, 1]])
    out = b.warp_batch(warp)
    if out.volume() < 0:
        out = out.mirror((0, 0, 1)).mirror((0, 0, 1))
    return out


def to_ring(m, deg, dR=0.0):
    return m.translate((dR, 0, 0)).rotate((0, 0, deg)).translate((c.RING_C[0], c.RING_C[1], 0))


def text(s, size):
    """글자 -> 단면 (맑은 고딕)."""
    from matplotlib.textpath import TextPath
    from matplotlib.font_manager import FontProperties
    p = TextPath((0, 0), s, size=size, prop=FontProperties(family="DejaVu Sans", weight="bold"))
    cs = mf.CrossSection([q[:-1][::-1] for q in p.to_polygons()])      # 글꼴 윤곽은 시계 방향이라 뒤집음
    b = cs.bounds(); return cs.translate((-(b[0] + b[2]) / 2, -(b[1] + b[3]) / 2))


def engrave(s, size, x, y, z, depth=0.5):
    """바깥면(x)에 글자를 파낼 물체. 밖에서 볼 때 바로 읽힘 (팔꿈치가 위)."""
    m = mf.Manifold.extrude(text(s, size), depth + 1)                                  # 글자 (가로, 세로, 깊이)
    t = np.array([[0, 0, 1, x - depth], [1, 0, 0, y], [0, 1, 0, z]], float)             # 가로 -> y, 세로 -> z, 깊이 -> x
    return m.transform(t)


_v5 = None


def fsr_station(deg):
    """V5 의 FSR 자리만 떼어 옴 (자리 기준 좌표). FSR 앞 턱은 0.85 mm 로 (예전 값 유지)."""
    global _v5
    if _v5 is None:
        _v5 = c.from_trimesh(m3mf.load(d1.SRC)[1][1])
    m = _v5.translate((-c.RING_C[0], -c.RING_C[1], 0)).rotate((0, 0, -deg))
    m = m ^ box(33, 60, -12.95, 12.95, -1, 40)
    m = max(m.decompose(), key=lambda q: q.volume())
    # 떼어 낸 끝에 남은 옛 다리 조각을 깎고 평평한 옆면을 만듦
    side = union([box(37.9, 40.51, *sorted((s * 11.5, s * 12.95)), 0, 28.5) for s in (1, -1)])
    return union([m, side]) + d1.fsr_lips()


def ring(size):
    dR = SIZES[size]
    parts = [to_ring(d1.station_frame(), a, dR) for a in (0, 180)] + [to_ring(fsr_station(a), a, dR) for a in (60, 120, 240, 300)]
    e, f = link("E", dR), link("F", dR)
    parts += [to_ring(e, 30), to_ring(e, 210), to_ring(e.mirror((0, 1, 0)), 150), to_ring(e.mirror((0, 1, 0)), 330), to_ring(f, 90), to_ring(f, 270)]
    m = union(parts)
    # 크기와 방향 표시: 손바닥 쪽 엄지 옆 자리가 아닌 FSR 빈 바깥면
    m -= to_ring(engrave(size, 9 if len(size) == 1 else 8, 40.51, 0, 15.5), 60, dR)
    m -= to_ring(prism_x([(-3.2, 21.5), (3.2, 21.5), (0, 26.0)], 40.0, 42), 60, dR)      # 팔꿈치 방향 화살표
    return m


if __name__ == "__main__":
    for s in SIZES:
        r = ring(s); b = r.bounding_box(); a, _, _ = c.overhang_area(r, 46)
        Le, Lf = (center_line(k, SIZES[s])[1][-1] - 2.4 for k in "EF")
        print(f"{s}: 덩어리 {c.one_body(r)}  크기 {np.round(np.subtract(b[3:], b[:3]), 1)}  다리 길이 EMG쪽 {Le:.1f}, FSR쪽 {Lf:.1f}  46도 넘는 아래면 {a:.0f} mm2")
