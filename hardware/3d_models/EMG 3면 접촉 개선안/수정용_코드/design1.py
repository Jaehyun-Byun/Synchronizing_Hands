"""1안: 지금 쓰는 V5 링에서 EMG 자리 두 곳과 FSR 앞 턱을 고치고, 떠 있는 카트리지 2개를 더함."""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common as c          # noqa: E402
import m3mf                 # noqa: E402
from common import box, prism, union   # noqa: E402

SRC = HERE.parents[1] / "Arm Band and Wrist Band.3mf"      # V5 원본 (읽기만 함)

# ---------- 카트리지 (원점 = 기판 앞면 가운데) ----------
IN_Y = c.PCB_W / 2 + 0.20        # 홈 안쪽 반폭
OUT_Y = 12.30                    # 바깥 반폭 (옆벽 0.85)
LIP_X0, LIP_X1 = -0.95, -0.10    # 앞 턱 (두께 0.85) -> 전극은 턱보다 1.05 mm 나옴
LIP_Y = 9.0                      # 앞 턱 안쪽 끝 (전극 끝 6.75)
BACK_X = c.PCB_T + 0.20          # 기판 뒤를 받치는 면
Z_LO = -c.PCB_L / 2 - 0.15       # 기판 손목 쪽 끝이 닿는 면
Z_BOT = Z_LO - 1.2               # 카트리지 바닥
Z_TOP = c.PCB_L / 2 - 0.25       # 지붕 끝 (플러그 몸통이 잭에 닿을 수 있게 기판 끝보다 짧게)
ROW = 9.0                        # 고무줄 두 줄의 위치 (가운데에서 +-)
HUMP_X = 8.9                     # 등마루 높이 (2안, 3안 포드가 같이 씀)
BAND_X = 9.4                     # 1안: 고무줄이 넘어가는 바닥 높이. 레일(6.42)보다 3 mm 높아야 고무줄이
SHO_Y = 10.9                     #      가파르게 넘어가서, 레일을 안으로 조이는 힘보다 누르는 힘이 커짐
TOP_X = 10.2                     # 1안 카트리지 윗면 (고무줄 홈 깊이 0.8)
SEAT_X = 6.42                    # 날개가 링에 걸리는 높이 -> 기판 앞면 r = 40.62 - 6.42 = 34.2


def sym(half):
    """오른쪽 반(y>=0) 점들을 좌우 대칭 다각형으로."""
    return list(half) + [(x, -y) for x, y in reversed(half)]


def channel_section(hump=HUMP_X):
    """ㄷ자 홈 + 등마루 단면 (xy). 바깥 다각형에서 안쪽 빈 곳을 뺌."""
    outer = sym([(LIP_X0, LIP_Y), (LIP_X0, OUT_Y - 0.4), (LIP_X0 + 0.4, OUT_Y), (5.2, OUT_Y), (5.8, OUT_Y - 0.6),
                 (5.8, 6.5), (hump - 0.9, 5.0), (hump, 4.0)])
    inner = [
        sym([(LIP_X0 - 1, LIP_Y), (LIP_X1, LIP_Y)]),                        # 앞 창
        sym([(LIP_X1, IN_Y), (BACK_X, IN_Y)]),                              # 기판 홈
        sym([(BACK_X - 0.01, 10.2), (3.6, 10.2), (4.2, 9.6), (4.2, 5.0), (6.2, 3.9), (6.8, 3.4)]),  # 부품, 잭 자리 (뒤 받침은 가장자리 1.05 mm 만)
    ]
    return outer, inner


def wing(side):
    """링 레일 바깥면에 걸리는 날개 (가운데 한 쌍). 아래쪽은 45도라 서포트가 없음."""
    s = side
    y = lambda a, b: (min(s * a, s * b), max(s * a, s * b))
    w = box(4.6, 8.0, *y(9.4, OUT_Y), -5.6, 3.2) + box(SEAT_X, 8.0, *y(9.4, 14.9), -5.6, 3.2)
    w = w.trim_by_plane((0, -s, 1), (-5.6 - OUT_Y) / np.sqrt(2))   # z - |y| >= -5.6 - 12.3
    w = w.trim_by_plane((-1, 0, 1), (-5.6 - 5.8) / np.sqrt(2))     # z - x  >= -5.6 - 5.8
    return w


def cartridge():
    _, inner = channel_section()
    outer = sym([(LIP_X0, LIP_Y), (LIP_X0, OUT_Y - 0.4), (LIP_X0 + 0.4, OUT_Y), (7.4, OUT_Y), (BAND_X, SHO_Y), (TOP_X, SHO_Y - 0.6)])
    body = prism(outer, Z_BOT, Z_TOP)
    for p in inner:
        body -= prism(p, Z_LO, Z_TOP + 5)
    # 손목 쪽 끝벽은 기판 앞면(x=0)보다 앞으로 안 나오게, 가운데는 펜으로 밀 구멍
    body -= box(-3, 0.0, -LIP_Y, LIP_Y, Z_BOT - 1, Z_LO + 0.01)
    body -= box(-3, 2.8, -4.0, 4.0, Z_BOT - 1, Z_LO + 0.01)
    parts = [body, wing(1), wing(-1)]
    # 팔꿈치 쪽 끝: 기판이 빠지지 않게 딸깍 걸리는 손가락
    for s in (1, -1):
        y = lambda a, b: (min(s * a, s * b), max(s * a, s * b))
        f = box(LIP_X0 + 0.4, 3.6, *y(IN_Y, OUT_Y), Z_TOP - 1, c.PCB_L / 2 + 2.3)
        zc = c.PCB_L / 2 + 0.10
        nib = c.prism_x([(s * (IN_Y + 0.05), zc), (s * (IN_Y - 0.75), zc + 0.75),
                         (s * (IN_Y - 0.75), zc + 1.1), (s * (IN_Y + 0.05), zc + 2.0)], LIP_X0 + 0.4, 3.6)
        parts += [f, nib]
    m = union(parts)
    # 윗면의 고무줄 홈 2개 (깊이 0.8, 옆면 45도)
    for z in (-ROW, ROW):
        m -= c.prism_y([(TOP_X + 1, z - 4.8), (BAND_X, z - 3.0), (BAND_X, z + 3.0), (TOP_X + 1, z + 4.8)], -13, 13)
    # 팔꿈치 방향 화살표
    return m - c.prism_x([(-2.6, -2.0), (2.6, -2.0), (0, 2.4)], TOP_X - 0.5, TOP_X + 1)


# ---------- 링 ----------
R0, R1 = 36.22, 40.62            # V5 레일 안쪽, 바깥쪽
OPEN = 12.85                     # 창 반폭 (V5 는 12.4)
BEAM_Z = 2.0
ZC = BEAM_Z + 1.4 - Z_BOT        # 카트리지 가운데의 링 높이 (1.4 = 8도 기울어도 보에 안 닿는 틈)
EAR = 17.45


def station_frame():
    """EMG 자리 틀 (자리 기준: x = r, y = s)."""
    parts = [box(R0, R1, -EAR, EAR, 0, BEAM_Z)]
    cuts = []
    for s in (1, -1):
        y = lambda a, b: (min(s * a, s * b), max(s * a, s * b))
        parts.append(box(R0, R1, *y(OPEN, 15.0), 0, c.RING_H))
        for zc, z_sol in ((ZC - ROW, 0.0), (ZC + ROW, 22.6)):
            zn = zc - 2.8                                    # 구멍 바닥
            # 다리가 붙는 덩어리 + 갈고리(바깥벽). 위쪽 귀의 아래는 45도
            if z_sol > 0:
                parts.append(c.prism_x([(s * 14.9, z_sol - 2.55), (s * EAR, z_sol), (s * EAR, zn + 0.1), (s * 14.9, zn + 0.1)], R0, R1))
            else:
                parts.append(box(R0, R1, *y(14.9, EAR), 0, zn + 0.1))
            top = zc + 4.0
            parts.append(c.prism_x([(s * 15.95, zn), (s * EAR, zn), (s * EAR, top - 0.6), (s * (EAR - 0.6), top),
                                    (s * 15.55, top), (s * 15.15, top - 0.4), (s * 15.15, zc + 2.8), (s * 15.95, zc + 2.0)], R0, R1))
            # 구멍: 레일 쪽 벽 1.4 mm 를 남기고 팜, 위로 0.9 mm 트임
            cuts.append(box(R0 - 1, R1 + 1, *y(14.25, 15.95), zn, zc + 2.0))
            end = c.RING_H + 1 if z_sol > 0 else top + 0.3       # 위 구멍은 레일 끝까지, 아래 구멍은 45도로 마무리
            cuts.append(c.prism_x([(s * 14.25, zc + 1.9), (s * 15.95, zc + 1.9), (s * 15.95, zc + 2.0), (s * 15.15, zc + 2.8),
                                   (s * 15.15, end + 0.9), (s * 14.25, end)], R0 - 1, R1 + 1))
    f = union(parts)
    for k in cuts:
        f -= k
    return f


def to_ring(m, deg):
    """자리 기준 -> 링 좌표."""
    return m.rotate((0, 0, deg)).translate((c.RING_C[0], c.RING_C[1], 0))


def fsr_lips():
    """V5 의 FSR 앞 턱(0.3 mm)은 노즐 0.4 로 출력 경로가 안 생김 -> 홈 안쪽으로 0.85 mm 까지 두껍게.
    홈 깊이 2.0 -> 1.45 (누름판 0.75 + FSR 0.45 = 1.2). 눌렸을 때 돌기 위치는 그대로."""
    return union([box(35.81, 36.66, *sorted((s * 8.8, s * 10.9)), 8.3, 27.2) for s in (1, -1)])


def ring():
    v5 = c.from_trimesh(m3mf.load(SRC)[1][1])
    m = v5
    for a in (0, 180):
        m -= to_ring(box(35.0, 42.0, -16.45, 16.45, -1, 40), a)     # 옛 EMG 자리(레일, 턱, 막힌 구멍) 제거
    m = union([m] + [to_ring(station_frame(), a) for a in (0, 180)] + [to_ring(fsr_lips(), a) for a in (60, 120, 240, 300)])
    return m, v5


def cart_in_station(m, dx=0.0, tilt=0.0, roll=0.0):
    """카트리지 좌표 -> 자리 좌표. dx = 바깥으로 밀린 거리, 기울기는 전극 면 기준."""
    return m.translate((c.EL_H, 0, 0)).rotate((0, tilt, roll)).translate((R1 - SEAT_X - c.EL_H + dx, 0, ZC))


if __name__ == "__main__":
    k = cartridge()
    r, v5 = ring()
    print("카트리지:", np.round(k.bounding_box(), 2), "부피", round(k.volume(), 1), "덩어리", c.one_body(k))
    print("링     :", np.round(r.bounding_box(), 2), "부피", round(r.volume(), 1), "덩어리", c.one_body(r), "/ V5", round(v5.volume(), 1))
    print("카트리지 가운데 높이 ZC =", round(ZC, 2))
