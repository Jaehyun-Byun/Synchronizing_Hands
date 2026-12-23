"""-2 시리즈에만 들어가는 것: 새끼 쪽 맞춤 패드(크기별), 팔꿈치 자."""
import sys
from pathlib import Path
import numpy as np, shapely
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import manifold3d as mf                                   # noqa: E402
import common as c, ring2                                 # noqa: E402
from common import box, prism, prism_y, union             # noqa: E402

FOOT_X = 34.0            # 발끝 반지름 (FSR 돌기 끝 33.56 보다 0.4 mm 바깥: 전극과 FSR 보다 먼저 눌리지 않게)
PAD_Z0, PAD_Z1 = 18.2, 29.6


def pad(size):
    """새끼 쪽 다리(270도)에 위에서 끼우는 패드. 가운데 홈에 척골(팔꿈치에서 이어지는 뼈 능선)이 들어감. 다리 기준 좌표."""
    dR = ring2.SIZES[size]; Q, _, _ = ring2.center_line("F", dR); q = Q[abs(Q[:, 1]) < 9.5]; h = min(9.5, 6.4 + dR / 2); w = h + 2.0; g = 0.4 * w      # 목 반폭, 발 반폭, 홈 반폭 (옆 FSR 자리와 0.6 mm 틈)
    strip = shapely.LineString(Q).buffer(ring2.THICK[dR] / 2 + 0.15, cap_style="flat")
    f, top = FOOT_X + dR, Q[:, 0].max()
    body = shapely.union_all([
        shapely.Polygon([(f, g), (f, w - 0.6), (f + 0.6, w), (f + 1.0, w), (f + 3.0, h), (f + 6.0, h), (top + 2.7, 4.0), (top + 2.7, -4.0), (f + 6.0, -h), (f + 3.0, -h), (f + 1.0, -w), (f + 0.6, -w), (f, 0.6 - w), (f, -g), (f + 4.2, -0.4 * g), (f + 4.2, 0.4 * g)])])
    P = np.array(body.exterior.coords)[:-1]
    m = prism(P, PAD_Z0, PAD_Z1)
    cut = prism(np.array(strip.exterior.coords)[:-1], PAD_Z0 - 1, ring2.Z_LINK + 0.15)
    # 다리 띠 바깥쪽 잎은 2 mm 만 남고, 안쪽은 발까지 이어짐
    m = max((m - cut).decompose(), key=lambda v: v.volume())
    # 팔꿈치 쪽 끝의 바늘 홈: 팔에 그은 펜 선을 여기에 맞춤
    return m - prism([(f - 1, 1.0), (f - 1, -1.0), (f + 6.5, 0.0)], PAD_Z1 - 40, PAD_Z1 + 1)


def ruler():
    """팔꿈치 자 (PLA). 턱을 팔꿈치 뼈 끝에 걸고 척골을 따라 눕힘. 눈금 5 mm, 숫자 cm.
    숫자는 턱의 반대쪽 면(z = 0, 출력할 때 바닥)에 거울상으로 새김 -> 턱이 팔 쪽을 향할 때 숫자가 바깥에서 바로 읽힘."""
    L, W, H = 155.0, 16.0, 2.4
    m = box(-3.0, L, -W / 2, W / 2, 0, H) + box(-3.0, 0.0, -W / 2 - 4, W / 2 + 4, 0, 11.0)
    for x in np.arange(40, L - 1, 5):
        d = 6.0 if x % 10 == 0 else 3.5
        m -= box(x - 0.4, x + 0.4, -W / 2 - 1, -W / 2 + d, -1, 0.6) + box(x - 0.4, x + 0.4, W / 2 - d * 0.5, W / 2 + 1, -1, 0.6)
    for n in range(4, 16):
        t = mf.Manifold.extrude(ring2.text(str(n), 6.0), 1.6).translate((n * 10, -1.6, -1.0)).mirror((0, 1, 0))
        m -= t
    return m


if __name__ == "__main__":
    for s in ring2.SIZES:
        p = pad(s); l = ring2.link("F", ring2.SIZES[s]); b = p.bounding_box()
        print(s, "패드 덩어리", c.one_body(p), "크기", np.round(np.subtract(b[3:], b[:3]), 1), "다리와 겹침", round(c.overlap(p, l), 3), "링과 겹침", round(c.overlap(ring2.to_ring(p, 270), ring2.ring(s)), 3),
              "뒤집어 출력할 때 아래면", round(c.overhang_area(p.rotate((180, 0, 0)), 46)[0]))
    r = ruler(); print("자", c.one_body(r), np.round(r.bounding_box(), 1))
