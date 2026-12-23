"""2안: 떨어진 포드 6개를 탄성 끈 두 줄로 꿰는 밴드. (EMG 2, FSR 3, FSR+IMU 1, 조임판 1)

포드 좌표: x = 바깥쪽, y = 둘레 방향, z = 팔꿈치 쪽. EMG 는 기판 앞면이 x=0, FSR 은 피부 쪽 면이 x=0.
두 끈은 z = +-ROW 를 지나고, 서로 따로 늘어나서 포드가 팔 굵기 변화를 따라 기움.
"""
import sys
from pathlib import Path

import manifold3d as mf
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common as c          # noqa: E402
import design1 as d1        # noqa: E402
from common import box, prism, prism_x, prism_y, union   # noqa: E402

ROW = 12.0            # 끈 두 줄의 높이 (가운데에서 +-)
CORD = 3.0            # 끈 지름 (2~3 mm)
HOLE = 3.6            # 끈 구멍 지름
COVER = 1.3           # 구멍 바깥 벽
EMG_HALF = 14.0       # EMG 포드 반폭 (끈이 나가는 곳)
ARC_TOP = 9.9         # 끈 가운데 선의 꼭대기 (잭 위로 넘어감)
ARC_END = 5.2         # 끈이 옆으로 나가는 높이
_sag = ARC_TOP - ARC_END
ARC_R = (EMG_HALF ** 2 + _sag ** 2) / (2 * _sag)
ARC_X = ARC_TOP - ARC_R


def teardrop(r, n=24):
    """(u, z) 물방울 단면: 위쪽이 45도라 서포트 없이 뚫림. 끝은 살짝 잘라 냄."""
    a = np.radians(np.linspace(135, 405, n))            # 135 -> 405 (= 45) 도, 아래로 돌아감
    p = [(r * np.cos(t), r * np.sin(t)) for t in a]
    tip = r * np.sqrt(2)
    cut = tip - 0.35
    return p + [(tip - cut, cut), (-(tip - cut), cut)]


def arc_tunnel(z):
    """EMG 포드 안을 활처럼 넘어가는 끈 구멍."""
    p = [(ARC_R + u, v) for u, v in teardrop(HOLE / 2)]
    cs = mf.CrossSection([np.array(p)])
    t = mf.Manifold.revolve(cs, 256)
    return t.translate((ARC_X, 0, z))


def flare(x, y, z, side, r=HOLE / 2 + 1.0):
    """구멍 입구를 공 모양으로 둥글려 끈이 쓸리지 않게."""
    return mf.Manifold.sphere(r, 40).translate((x - 0.3, y + side * 1.3, z))


def arrow(x_face, z, depth=0.5):
    """바깥면에 새기는 삼각형: 뾰족한 쪽이 팔꿈치."""
    return prism_x([(-2.6, z - 1.9), (2.6, z - 1.9), (0, z + 2.1)], x_face - depth, x_face + 2)


def emg_pod():
    outer, inner = d1.channel_section()
    body = prism(outer, d1.Z_BOT, d1.Z_TOP)
    # 끈이 지나는 두 갈비
    ro = ARC_R + HOLE / 2 + COVER
    half = np.degrees(np.arcsin(EMG_HALF / ro))
    arc = [(ARC_X + ro * np.cos(np.radians(t)), ro * np.sin(np.radians(t))) for t in np.linspace(-half, half, 41)]
    rib = arc + [(3.4, EMG_HALF), (1.4, d1.OUT_Y - 0.3), (1.4, -d1.OUT_Y + 0.3), (3.4, -EMG_HALF)]
    h = HOLE / 2 + 1.4
    f = 0.62
    low = prism(rib, d1.Z_BOT, -ROW + h)
    up = prism(rib, ROW - h, min(ROW + h + 0.5, d1.Z_TOP))
    taper_h = EMG_HALF * (1 - f)
    cs = mf.CrossSection([np.array(rib) * f])
    taper = mf.Manifold.extrude(cs, taper_h, 0, 0.0, (1 / f, 1 / f)).translate((0, 0, ROW - h - taper_h))
    # 아래 갈비 위쪽도 비스듬히 (모서리가 옷에 안 걸리게)
    cs2 = mf.CrossSection([np.array(rib)])
    top_t = mf.Manifold.extrude(cs2, 2.0, 0, 0.0, (0.86, 0.86)).translate((0, 0, -ROW + h))
    m = union([body, low, up, taper, top_t])
    for p in inner:
        m -= prism(p, d1.Z_LO, d1.Z_TOP + 5)
    m -= box(-3, 0.0, -d1.LIP_Y, d1.LIP_Y, d1.Z_BOT - 1, d1.Z_LO + 0.01)
    m -= box(-3, 2.8, -4.0, 4.0, d1.Z_BOT - 1, d1.Z_LO + 0.01)
    m = union([m] + fingers())
    for z in (-ROW, ROW):
        m -= arc_tunnel(z)
        for s in (1, -1):
            m -= flare(ARC_END, s * EMG_HALF, z, s)
    return m - arrow(ARC_X + ro, ROW, 0.6)


def fingers():
    """기판이 팔꿈치 쪽으로 빠지지 않게 딸깍 걸리는 손가락 (1안 카트리지와 같음)."""
    out = []
    zc = c.PCB_L / 2 + 0.10
    for s in (1, -1):
        y0, y1 = sorted((s * d1.IN_Y, s * d1.OUT_Y))
        out.append(box(d1.LIP_X0 + 0.4, 3.6, y0, y1, d1.Z_TOP - 1, c.PCB_L / 2 + 2.3))
        out.append(prism_x([(s * (d1.IN_Y + 0.05), zc), (s * (d1.IN_Y - 0.75), zc + 0.75),
                            (s * (d1.IN_Y - 0.75), zc + 1.1), (s * (d1.IN_Y + 0.05), zc + 2.0)], d1.LIP_X0 + 0.4, 3.6))
    return out


# ---------- FSR 포드 (지금 쓰는 FSR 누름판 20 x 17.8 x 0.75 + 지름 11 돌기를 그대로 끼움) ----------
F_HALF = 12.5
F_LIP = 0.85          # 앞 턱 두께 (V5 는 0.3 이라 노즐 0.4 로는 안 나올 수 있음)
F_SLOT = 1.55         # 홈 깊이 = 누름판 0.75 + FSR 0.45 + 여유
F_BACK = 4.75         # 등판 바깥면
F_Z0, F_Z1 = -16.0, 16.3
ACT_W, ACT_L, ACT_T, BUMP_D, ACT_H = 20.0, 17.8, 0.75, 11.0, 4.1
CORD_X = F_LIP + F_SLOT + 1.0 + HOLE / 2       # 끈 가운데 높이


def fsr_slot(z_top, x_shift=0.0):
    """앞이 열린 T 홈 + 누름판 멈춤 돌기."""
    s = prism([(-1, -8.8), (F_LIP, -8.8), (F_LIP, -10.6), (F_LIP + F_SLOT, -10.6),
               (F_LIP + F_SLOT, 10.6), (F_LIP, 10.6), (F_LIP, 8.8), (-1, 8.8)], -ACT_L / 2 - 0.1, z_top)
    for k in (1, -1):
        y0, y1 = sorted((k * 8.7, k * 10.7))
        s -= prism_y([(F_LIP - 0.1, 9.0), (F_LIP + 0.65, 9.65), (F_LIP + 0.65, 10.0), (F_LIP - 0.1, 11.2)], y0, y1)
    return s.translate((x_shift, 0, 0))


def fsr_body(half=F_HALF):
    ch = 0.8
    return prism([(ch, -half), (0, -half + ch), (0, half - ch), (ch, half), (F_BACK, half), (F_BACK, -half)], F_Z0, F_Z1)


def fsr_pod(imu=False):
    x_out = CORD_X + HOLE / 2 + COVER
    h = HOLE / 2 + 1.4
    z0 = ROW - h
    rise = x_out - F_BACK
    ribs = [prism_y([(3.0, F_Z0), (x_out, F_Z0), (x_out, -ROW + h), (x_out - rise, -ROW + h + rise), (3.0, -ROW + h + rise)], -F_HALF, F_HALF),
            prism_y([(3.0, z0 - (x_out - 3.0)), (x_out, z0), (x_out, F_Z1), (3.0, F_Z1)], -F_HALF, F_HALF)]
    parts = [fsr_body()] + ribs
    if imu:
        parts += imu_block(x_out)
    m = union(parts)
    if imu:
        m -= imu_slot(x_out)
    m -= fsr_slot(F_Z1 + 1)
    for z in (-ROW, ROW):
        m -= prism_y([(CORD_X + u, z + v) for u, v in teardrop(HOLE / 2)], -F_HALF - 1, F_HALF + 1)
        for s in (1, -1):
            m -= flare(CORD_X, s * F_HALF, z, s)
    return m - arrow(x_out, ROW)


IMU_FLOOR = -12.6     # IMU 기판 아래 끝
IMU_DEEP = 1.95       # V5 와 같은 홈 깊이
IMU_LIP = 1.0


def imu_block(x0):
    zt = IMU_FLOOR + c.IMU_L + 1.9
    return [box(F_BACK - 1, x0 + IMU_DEEP + IMU_LIP, -F_HALF, F_HALF, F_Z0, zt)]


def imu_slot(x0):
    zt = IMU_FLOOR + c.IMU_L + 1.9
    s = box(x0, x0 + IMU_DEEP, -10.95, 10.95, IMU_FLOOR, zt + 1)
    s += box(x0 + IMU_DEEP - 0.01, x0 + IMU_DEEP + IMU_LIP + 1, -9.4, 9.4, IMU_FLOOR + 1.5, zt + 1)
    zc = IMU_FLOOR + c.IMU_L + 0.15
    for k in (1, -1):                                       # 위로 빠지지 않게 멈춤 돌기
        y0, y1 = sorted((k * 9.3, k * 11.0))
        s -= prism_y([(x0 + IMU_DEEP + 0.1, zc), (x0 + IMU_DEEP - 0.6, zc + 0.7), (x0 + IMU_DEEP - 0.6, zc + 0.9), (x0 + IMU_DEEP + 0.1, zc + 1.6)], y0, y1)
    return s


# ---------- 조임판: 새끼손가락 쪽 틈에서 끈 네 끝을 열쇠구멍에 끼워 잠금 ----------
P_HALF, P_T, P_Z = 8.5, 4.0, 19.0
P_OFF = 2.8                      # 같은 줄의 두 끝이 서로 비켜 가는 높이 차이


def keyhole(z, s):
    """끈은 y = s 쪽에서 피부 쪽 면으로 들어와 큰 구멍으로 나옴. 놓으면 당겨져서 좁은 틈(2.0 -> 1.3)에 끼임."""
    big = c.rod((-1, -s * 3.6, z), (P_T + 1, -s * 3.6, z), 3.9)
    slit = prism_x([(-s * 3.6, z - 1.0), (-s * 3.6, z + 1.0), (s * 4.4, z + 0.65), (s * 4.4, z - 0.65)], -1, P_T + 1)
    lead = prism_x([(-s * 3.6, z - 1.9), (-s * 3.6, z + 1.9), (s * 0.2, z + 0.8), (s * 0.2, z - 0.8)], -1, P_T + 1)
    end = c.rod((-1, s * 4.4, z), (P_T + 1, s * 4.4, z), 1.3, 24)
    return union([big, slit, lead, end])


def tension_plate():
    """납작하게 출력 (x 가 출력 높이)."""
    r = 3.0
    m = mf.Manifold.batch_hull([c.rod((0, sy * (P_HALF - r), sz * (P_Z - r)), (P_T, sy * (P_HALF - r), sz * (P_Z - r)), 2 * r)
                                for sy in (1, -1) for sz in (1, -1)])
    for z in (-ROW, ROW):
        for s in (1, -1):
            m -= keyhole(z + s * P_OFF, s)
    return m - box(-1, P_T + 1, -5.0, 5.0, -5.5, 5.5)


# ---------- 가짜 부품 ----------
def actuator():
    """지금 쓰는 FSR 누름판. 기준: 돌기 가운데가 (y,z)=(0,0), 등판에 FSR 0.45 를 두고 붙음."""
    xb = F_LIP + F_SLOT - c.FSR_T                       # 누름판 뒷면
    base = box(xb - ACT_T, xb, -ACT_W / 2, ACT_W / 2, -ACT_L / 2, ACT_L / 2)
    bump = c.rod((xb - ACT_H, 0, 0), (xb - ACT_T, 0, 0), BUMP_D)
    fsr = c.rod((xb, 0, 0), (xb + c.FSR_T, 0, 0), c.FSR_D) + box(xb, xb + c.FSR_T, -c.FSR_TAIL / 2, c.FSR_TAIL / 2, 0, 24)
    return {"act": base + bump, "fsr": fsr}


def imu_board():
    x0 = CORD_X + HOLE / 2 + COVER
    return box(x0 + 0.1, x0 + 0.1 + c.IMU_T, -c.IMU_W / 2, c.IMU_W / 2, IMU_FLOOR, IMU_FLOOR + c.IMU_L)


if __name__ == "__main__":
    for n, m in (("EMG 포드", emg_pod()), ("FSR 포드", fsr_pod()), ("FSR+IMU 포드", fsr_pod(True)), ("조임판", tension_plate())):
        print(f"{n:12s} 크기 {np.round(m.bounding_box(), 2)} 부피 {m.volume():.0f} 덩어리 {c.one_body(m)}")
    print("끈 높이: EMG 전극 끝에서", round(ARC_END + c.EL_H, 2), " FSR 돌기 끝에서",
          round(CORD_X - (F_LIP + F_SLOT - c.FSR_T - ACT_H), 2), " 활 반지름", round(ARC_R, 1))
