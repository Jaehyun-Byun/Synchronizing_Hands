"""3안: 손목시계처럼. EMG 포드 2개가 시계 알, 25 mm 신축 스트랩 2개가 줄. FSR 포드는 스트랩에 끼워 옮김.

포드 좌표는 2안과 같음 (x = 바깥쪽, y = 둘레 방향, z = 팔꿈치 쪽).
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common as c          # noqa: E402
import design1 as d1        # noqa: E402
import design2 as d2        # noqa: E402
from common import box, prism, prism_x, prism_y, union   # noqa: E402

STRAP_W, STRAP_T = 25.0, 2.0
SLOT_Z = 13.4                    # 스트랩 구멍 반높이 (26.8 = 25 + 1.8)
SLOT_T = 3.3                     # 스트랩 구멍 두께

# ---------- EMG 포드 (시계 알) ----------
HUMP = 8.4                       # 등마루 높이 (끈이 위로 안 지나가서 1, 2안보다 낮음)
LUG_X0, LUG_X1 = 1.2, 5.6        # 고리 두께 방향: 피부에 가깝게 -> 옆으로 덜 넘어감
SLOT_Y0 = 13.7
SLOT_Y1 = SLOT_Y0 + SLOT_T
LUG_Y = SLOT_Y1 + 2.7            # 고리 막대 두께 2.7


def emg_pod():
    outer, inner = d1.channel_section(HUMP)
    body = prism(outer, d1.Z_BOT, d1.Z_TOP)
    ch = 0.9
    lug = d1.sym([(LUG_X0, LUG_Y - ch), (LUG_X0 + ch, LUG_Y), (LUG_X1 - ch, LUG_Y), (LUG_X1, LUG_Y - ch)])
    m = body + prism(lug, d1.Z_BOT, d1.Z_TOP)
    for p in inner:
        m -= prism(p, d1.Z_LO, d1.Z_TOP + 5)
    m -= box(-3, 0.0, -d1.LIP_Y, d1.LIP_Y, d1.Z_BOT - 1, d1.Z_LO + 0.01)
    m -= box(-3, 2.8, -4.0, 4.0, d1.Z_BOT - 1, d1.Z_LO + 0.01)
    for s in (1, -1):                                   # 스트랩 구멍: 위 모서리는 45도
        a, b, k = s * SLOT_Y0, s * SLOT_Y1, s * 1.1
        m -= prism_x([(a, -SLOT_Z), (b, -SLOT_Z), (b, SLOT_Z - 1.1), (b - k, SLOT_Z), (a + k, SLOT_Z), (a, SLOT_Z - 1.1)], -2, 12)
        # 고리 바깥 모서리(위, 아래)를 비스듬히: 옷과 피부에 안 걸리게
        y1 = s * (LUG_Y + 1)
        m -= prism_x([(y1, d1.Z_TOP + 1), (y1, d1.Z_TOP - 3.4), (s * (LUG_Y - 2.4), d1.Z_TOP + 1)], -2, 12)
    m = union([m] + d2.fingers())
    return m - prism_x([(-2.4, 8.0), (2.4, 8.0), (0, 11.8)], HUMP - 0.5, HUMP + 1)


# ---------- FSR 포드 ----------
WALL_IN = 1.3
TUN_X0 = d2.F_LIP + d2.F_SLOT + WALL_IN          # 스트랩 굴 안쪽 면
TUN_X1 = TUN_X0 + SLOT_T
PLATE = 1.5
X_OUT = TUN_X1 + PLATE
FZ = 16.4


def fsr_pod(imu=False):
    h, ch = d2.F_HALF, 0.8
    sec = [(ch, -h), (0, -h + ch), (0, h - ch), (ch, h), (X_OUT - ch, h), (X_OUT, h - ch), (X_OUT, -h + ch), (X_OUT - ch, -h)]
    m = prism(sec, -FZ, FZ)
    if imu:
        zt = d2.IMU_FLOOR + c.IMU_L + 1.9
        m += box(X_OUT - 1.0, X_OUT + d2.IMU_DEEP + d2.IMU_LIP, -h, h, -FZ, zt)
        m -= d2.imu_slot(X_OUT)
    tun = box(TUN_X0, TUN_X1, -h - 1, h + 1, -SLOT_Z, SLOT_Z)
    for y in (-6.0, 0.0, 6.0):                          # 스트랩이 미끄러지지 않게 세로 이빨 3줄 (0.5 mm)
        tun -= prism([(TUN_X0 - 0.1, y - 0.9), (TUN_X0 + 0.5, y - 0.3), (TUN_X0 + 0.5, y + 0.3), (TUN_X0 - 0.1, y + 0.9)], -SLOT_Z, SLOT_Z)
    m -= tun
    for s in (1, -1):                                   # 굴 입구 모서리 둥글림
        m -= prism([(TUN_X0 + 0.1, s * h - s * 0.9), (TUN_X0 - 0.8, s * (h + 0.1)), (TUN_X0 + 0.1, s * (h + 0.1))], -SLOT_Z, SLOT_Z)
    m -= d2.fsr_slot(FZ + 1)
    if imu:
        return m - d2.arrow(X_OUT, 14.0 - 0.2, 0.5).scale((1, 1, 1))
    return m - prism_x([(-3.4, -2.6), (3.4, -2.6), (0, 2.8)], X_OUT - 0.5, X_OUT + 1)


# ---------- 가짜 스트랩 (검사, 그림용) ----------
def imu_board():
    return box(X_OUT + 0.1, X_OUT + 0.1 + c.IMU_T, -c.IMU_W / 2, c.IMU_W / 2, d2.IMU_FLOOR, d2.IMU_FLOOR + c.IMU_L)


def strap_in_fsr():
    x0 = TUN_X0 + 0.55
    return box(x0, x0 + STRAP_T, -20, 20, -STRAP_W / 2, STRAP_W / 2)


if __name__ == "__main__":
    for n, m in (("EMG 포드", emg_pod()), ("FSR 포드", fsr_pod()), ("FSR+IMU 포드", fsr_pod(True))):
        print(f"{n:12s} 크기 {np.round(m.bounding_box(), 2)} 부피 {m.volume():.0f} 덩어리 {c.one_body(m)}")
