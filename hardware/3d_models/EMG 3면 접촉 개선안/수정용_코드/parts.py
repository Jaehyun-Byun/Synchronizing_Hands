"""EMG 3면 접촉 개선: 링에 끼우는 부품들.
좌표 = 기판 앞면 가운데가 원점. x = 팔 바깥쪽(+), y = 둘레, z = 팔꿈치 쪽(+). 전극 끝은 x = -2.0
"""
import sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common as c, design1 as d1                      # noqa: E402
from common import box, prism, prism_x, prism_y, union  # noqa: E402

sym = d1.sym
ROW = d1.ROW                     # 고무줄 두 줄 위치 +-9 (예전 값 유지)
RAIL_X = d1.SEAT_X               # 링 레일 바깥면 6.42 -> 전극 끝이 FSR 돌기보다 1.36 mm 안쪽 (유지)

# ---------------------------------------------------------------- 받침 (1안, 3안 공용)
SHO_X = 6.0                      # 어깨 면 (천장 두께 1.8): 1안은 여기에 스펀지를 붙임
HUMP_X = 8.0                     # 잭 덮개 윗면
WING_X = 8.4                     # 날개 윗면
RIDGE_X = 7.9                    # 시소 날이 앉는 홈 바닥 (z = 0, 양쪽 옆벽 바로 위)
RISE_Y = 11.35                   # 날개 기둥 안쪽 면 (이 안쪽은 스펀지 자리)


def _snap(z_top):
    """팔꿈치 쪽 끝: 기판이 빠지지 않게 딸깍 걸리는 손가락 (예전 1안과 같은 치수)."""
    out = []
    for s in (1, -1):
        y = lambda a, b: (min(s * a, s * b), max(s * a, s * b))
        zc = c.PCB_L / 2 + 0.10
        out += [box(d1.LIP_X0 + 0.4, 3.6, *y(d1.IN_Y, d1.OUT_Y), z_top - 1, c.PCB_L / 2 + 2.3),
                prism_x([(s * (d1.IN_Y + 0.05), zc), (s * (d1.IN_Y - 0.75), zc + 0.75), (s * (d1.IN_Y - 0.75), zc + 1.1), (s * (d1.IN_Y + 0.05), zc + 2.0)],
                        d1.LIP_X0 + 0.4, 3.6)]
    return out


def _end_wall(m, front=0.0):
    """손목 쪽 끝벽: 기판 앞면보다 앞으로 안 나오게, 가운데는 펜으로 밀 구멍."""
    m -= box(-4, front, -d1.LIP_Y, d1.LIP_Y, d1.Z_BOT - 1, d1.Z_LO + 0.01)
    return m - box(-4, 2.8, -4.0, 4.0, d1.Z_BOT - 1, d1.Z_LO + 0.01)


def tray():
    """모듈 받침. 전극 옆 턱은 전극보다 1.05 mm 뒤 (예전 값 유지)이고 모듈과 함께 움직임."""
    L0, L1, Z0, Z1 = d1.LIP_X0, d1.LIP_X1, d1.Z_BOT, d1.Z_TOP
    body = prism(sym([(L0, d1.LIP_Y), (L0, d1.OUT_Y - 0.4), (L0 + 0.4, d1.OUT_Y), (SHO_X, d1.OUT_Y), (SHO_X, 0.0)]), Z0, Z1)
    # 잭 덮개: 가운데(z = 0.2)부터 팔꿈치 쪽 끝까지, 아래쪽은 45도
    hump = prism(sym([(SHO_X - 1.0, 5.9), (SHO_X, 5.7), (7.5, 4.8), (HUMP_X, 4.2)]), Z0, Z1).trim_by_plane((-1, 0, 1), (0.2 - HUMP_X) / np.sqrt(2))
    body = body + hump
    for p in (sym([(L0 - 1, d1.LIP_Y), (L1, d1.LIP_Y)]), sym([(L1, d1.IN_Y), (d1.BACK_X, d1.IN_Y)]),
              sym([(d1.BACK_X - 0.01, 10.2), (3.6, 10.2), (4.2, 9.6), (4.2, 0.0)])):
        body -= prism(p, d1.Z_LO, Z1 + 5)
    body = _end_wall(body - prism(sym([(4.1, 5.0), (4.2, 5.0), (6.2, 3.9), (6.8, 3.4)]), c.PCB_L / 2 - c.JACK_L - 0.4, Z1 + 5))
    parts = [body] + _snap(Z1)
    # 날개: 링 레일에 걸려 받침이 안으로 빠지지 않게 함. 윗면의 얕은 홈은 3안 시소판의 날이 앉는 자리
    for s in (1, -1):
        y = lambda a, b: (min(s * a, s * b), max(s * a, s * b))
        w = box(SHO_X - 1.0, WING_X, *y(RISE_Y, d1.OUT_Y), -5.6, 3.2) + box(RAIL_X, WING_X, *y(RISE_Y, 14.9), -5.6, 3.2)
        parts.append(w.trim_by_plane((0, -s, 1), (-5.6 - d1.OUT_Y) / np.sqrt(2)))
    m = union(parts)
    return m - prism_y([(RIDGE_X, -0.7), (RIDGE_X, 0.7), (WING_X + 0.1, 1.5), (WING_X + 0.1, -1.5)], -16, 16)


# ---------------------------------------------------------------- 1안: 스펀지 + 뚜껑
FOAM_T, FOAM_W, FOAM_L = 5.0, 5.0, 32.0        # 자르기 전 스펀지 두께, 폭, 길이 (한쪽에 1개씩, 모듈당 2개)
FOAM_ON = 4.0                                  # 뚜껑을 닫았을 때 두께 (1 mm 눌린 상태로 시작)
LID_IN = SHO_X + FOAM_ON                       # 10.0
LID_G, LID_X = LID_IN + 2.0, LID_IN + 2.8      # 고무줄 홈 바닥, 바깥면
LID_Y, LEG_Y = 14.4, 12.95


def lid():
    """스펀지 뚜껑 (PLA/PETG). 다리가 링 레일에 닿아 멈추므로 고무줄 세기와 상관없이 스펀지 눌림이 같음."""
    z0, z1 = -16.0, 16.0
    m = box(LID_IN, LID_X, -LID_Y, LID_Y, z0, z1)
    m += box(RAIL_X, LID_IN + 0.1, LEG_Y, LID_Y, z0, z1) + box(RAIL_X, LID_IN + 0.1, -LID_Y, -LEG_Y, z0, z1)
    # 받침 날개가 움직일 자리, 잭 덮개가 나올 자리
    for s in (1, -1):
        m -= box(0, 30, *sorted((s * 10.9, s * 20)), -6.8, 4.4)
    m -= prism_x([(-6.4, 30), (-6.4, -4.4), (-3.4, -7.4), (3.4, -7.4), (6.4, -4.4), (6.4, 30)], 0, 30)
    for z in (-ROW, ROW):
        m -= prism_y([(LID_X + 1, z - 4.8), (LID_G, z - 3.0), (LID_G, z + 3.0), (LID_X + 1, z + 4.8)], -20, 20)
    return m


def foam(t=FOAM_ON):
    return union([box(SHO_X, SHO_X + t, *sorted((s * 6.15, s * (6.15 + FOAM_W))), -FOAM_L / 2, FOAM_L / 2) for s in (1, -1)])


# ---------------------------------------------------------------- 3안: 시소판
ROCK_IN, ROCK_G, ROCK_X = 10.6, 12.6, 13.4
ROCK_Y, ROCK_Z = 12.6, 13.4


def rocker():
    """시소판 (PLA/PETG). 고무줄 두 줄은 이 판을 누르고, 판은 가운데(z = 0) 날로만 받침 옆벽을 누름 -> 받침이 앞뒤로 자유롭게 기움."""
    m = prism(sym([(ROCK_IN, ROCK_Y), (ROCK_X - 0.6, ROCK_Y), (ROCK_X, ROCK_Y - 0.6)]), -ROCK_Z, ROCK_Z)
    r = 0.6
    edge = [(RIDGE_X + r - r * np.cos(a), r * np.sin(a)) for a in np.radians(np.linspace(-60, 60, 9))] + [(ROCK_IN + 0.1, 2.0), (ROCK_IN + 0.1, -2.0)]
    for s in (1, -1):
        m += prism_y(edge, *sorted((s * 11.4, s * ROCK_Y)))                                   # 날 (옆벽 바로 위)
        m += box(7.0, ROCK_IN + 0.1, *sorted((s * 9.4, s * 11.05)), -2.4, 2.4)                 # 옆으로 안 미끄러지게 하는 귀
    m -= prism(sym([(ROCK_IN - 1, 6.4), (ROCK_IN + 0.8, 5.6)]), -1, 30)                        # 잭 덮개가 기울 자리
    for z in (-ROW, ROW):
        m -= prism_y([(ROCK_X + 1, z - 4.4), (ROCK_G, z - 2.6), (ROCK_G, z + 2.6), (ROCK_X + 1, z + 4.4)], -20, 20)
    return m


# ---------------------------------------------------------------- 2안: 말랑한 전극 캡 + 칸막이
CAP_T, CAP_ON = 3.0, 2.4                       # 캡 두께, 찼을 때 두께
MASK_T = 1.2
SHIFT2 = 2.4                                   # 캡 두께만큼 모듈을 바깥으로 뺌 -> 캡 끝이 예전 전극 끝과 같은 자리
SEAT2 = RAIL_X - SHIFT2                        # 4.02
BAND2, TOP2 = 8.0, 8.8


def mask():
    """전극 사이 칸막이 (TPU). 캡을 붙일 때 자리를 잡아 주고, 캡끼리 닿지 않게 막음."""
    m = box(-MASK_T, 0, -11.15, 11.15, -16.6, 16.6)
    for k in (-1, 0, 1):
        m -= box(-5, 5, -c.EL_W / 2 - 0.2, c.EL_W / 2 + 0.2, k * c.EL_P - c.EL_L / 2 - 0.2, k * c.EL_P + c.EL_L / 2 + 0.2)
    return m


def caps(t=CAP_T):
    return union([box(-c.EL_H - t, -c.EL_H, -c.EL_W / 2, c.EL_W / 2, k * c.EL_P - 3.0, k * c.EL_P + 3.0) for k in (-1, 0, 1)])


def cartridge2():
    """2안 카트리지: 예전 1안 카트리지에서 칸막이 두께만큼 앞 홈을 넓히고, 링에 걸리는 날개를 2.4 mm 옮김."""
    f1 = -MASK_T - 0.10; f0 = f1 - 0.85
    body = prism(sym([(f0, d1.LIP_Y), (f0, d1.OUT_Y - 0.4), (f0 + 0.4, d1.OUT_Y), (6.0, d1.OUT_Y), (BAND2, d1.SHO_Y), (TOP2, d1.SHO_Y - 0.6)]), d1.Z_BOT, d1.Z_TOP)
    for p in (sym([(f0 - 1, d1.LIP_Y), (f1, d1.LIP_Y)]), sym([(f1, d1.IN_Y), (d1.BACK_X, d1.IN_Y)]),
              sym([(d1.BACK_X - 0.01, 10.2), (3.6, 10.2), (4.2, 9.6), (4.2, 5.0), (6.2, 3.9), (6.8, 3.4)])):
        body -= prism(p, d1.Z_LO, d1.Z_TOP + 5)
    body = _end_wall(body, front=f1)
    parts = [body] + _snap(d1.Z_TOP)
    for s in (1, -1):
        y = lambda a, b: (min(s * a, s * b), max(s * a, s * b))
        w = box(3.6, 6.0, *y(11.6, d1.OUT_Y), -5.6, 3.2) + box(SEAT2, 6.0, *y(11.6, 14.9), -5.6, 3.2)
        parts.append(w.trim_by_plane((0, -s, 1), (-5.6 - d1.OUT_Y) / np.sqrt(2)))
    m = union(parts)
    for z in (-ROW, ROW):
        m -= prism_y([(TOP2 + 1, z - 4.8), (BAND2, z - 3.0), (BAND2, z + 3.0), (TOP2 + 1, z + 4.8)], -13, 13)
    return m - prism_x([(-2.6, -2.0), (2.6, -2.0), (0, 2.4)], TOP2 - 0.5, TOP2 + 1)


# ---------------------------------------------------------------- 검사
def tilt(m, dx=0., pitch=0., roll=0., base=0.):
    """전극 끝 가운데를 축으로 기울이고 dx 만큼 밖으로 밈 (기판 좌표 유지). base = 2안처럼 처음부터 밖에 있는 거리"""
    return m.translate((c.EL_H, 0, 0)).rotate((0, pitch, roll)).translate((-c.EL_H + dx + base, 0, 0))


if __name__ == "__main__":
    mod = c.emg_module(); M = union(list(mod.values()))
    fr = d1.station_frame().translate((-(d1.R1 - RAIL_X), 0, -d1.ZC))
    P = dict(받침=tray(), 뚜껑=lid(), 시소판=rocker(), 칸막이=mask(), 카트리지2=cartridge2())
    for n, m in P.items():
        a, _, _ = c.overhang_area(m if n not in ("뚜껑", "시소판") else m.rotate((0, 90, 0)), 46)
        print(f"{n}: 덩어리 {c.one_body(m)}  크기 {np.round(np.subtract(m.bounding_box()[3:], m.bounding_box()[:3]), 1)}  45도 넘는 아래면 {a:.0f} mm2")
    z = lambda a, b: round(c.overlap(a, b), 3)
    print("모듈-받침", z(M, P["받침"]), "| 모듈-카트리지2", z(M, P["카트리지2"]), "| 칸막이-모듈", z(P["칸막이"], M), "| 칸막이-카트리지2", z(P["칸막이"], P["카트리지2"]), "| 캡-칸막이", z(caps(), P["칸막이"]))
    print("받침-링", z(P["받침"], fr), "| 뚜껑-링", z(P["뚜껑"], fr), "| 뚜껑-받침", z(P["뚜껑"], P["받침"]), "| 시소-받침", z(P["시소판"], P["받침"]), "| 스펀지-받침", z(foam(), P["받침"]), "| 스펀지-뚜껑", z(foam(), P["뚜껑"]))
    print("카트리지2-링", z(P["카트리지2"].translate((SHIFT2, 0, 0)), fr))
    print("\n기울기 여유 (밀린 거리 dx, 앞뒤 기울기, 좌우 기울기) -> 겹침 mm3")
    for dx, p, r in ((1, 5, 0), (1, 8, 0), (1, -5, 0), (1, 0, 3), (2, 8, 0), (2, -8, 0), (3, 5, 2), (3, 0, 0)):
        k = tilt(P["받침"], dx, p, r); k2 = tilt(P["카트리지2"], dx, p, r, SHIFT2); pl = tilt(mod["plug"], dx, p, r)
        g0 = c.rod((RIDGE_X, 0, 0), (RIDGE_X + 0.01, 0, 0), 0.01, 4); q0 = tilt(g0, dx, p, r).bounding_box(); g1 = g0.bounding_box()
        ro = P["시소판"].translate(tuple((np.array(q0[:3]) + q0[3:] - g1[:3] - np.array(g1[3:])) / 2 + (0.03, 0, 0)))   # 날이 홈을 따라감
        print(f"  dx {dx} 앞뒤 {p:+d} 좌우 {r}: 받침-링 {z(k, fr)}, 받침-뚜껑 {z(k, P['뚜껑'])}, 받침-시소 {z(k, ro)}, 플러그-뚜껑 {z(pl, P['뚜껑'])}, 카트리지2-링 {z(k2, fr)}")
