"""TPU 손목 밴드: 원형 화면(GC9A01 1.28") 케이스 + 진동모터 4개 + 시계줄(구멍 + 똑딱 기둥).

실행 (프로젝트 폴더에서):
    uv run --no-project --with manifold3d --with numpy --with matplotlib python hardware/wrist_band/make_wrist_band.py

결과 (hardware/wrist_band/):
    wrist_band_pins_straight.stl  화면 핀(헤더)을 지금처럼 곧게 둔 채로 넣는 판 (두꺼움)
    wrist_band_pins_bent.stl      핀을 팔꿈치 쪽으로 90도 눕혀서 넣는 판 (얇음, 추천)
    wrist_band_preview.png

출력: TPU 95A, 바닥에 납작하게 눕혀서 (화면 쪽이 위). 서포트 없음.

좌표 (납작하게 편 상태): X = 손목 둘레 방향 (- = 엄지 쪽 줄, + = 새끼 쪽 줄),
Y = 팔 길이 방향 (+ = 팔꿈치 쪽), Z = 바깥쪽 (0 = 피부에 닿는 면).
화면은 손등 위, 핀 달린 사각형 꼬리는 팔꿈치 쪽.
진동모터 4개: 손등(케이스 밑), 엄지 쪽, 손바닥 쪽, 새끼 쪽. 모두 피부 쪽으로 열린 칸, 모터 뒤 양면테이프로 붙임.
잠금: 새끼 쪽 줄 끝의 기둥을 엄지 쪽 줄 구멍에 끼움 (줄을 조여서 꽂는 방식).
선: 모터마다 줄 바깥면 홈을 따라 케이스 안으로, 화면 핀과 같이 팔꿈치 쪽 꼬리 끝으로 나감.

# 실측 = 사용자가 잰 값, # 추정 = 사진 비례로 추정한 값 (자로 재서 고치면 됨)
"""
from pathlib import Path

import manifold3d as mf
import numpy as np

# ---------- 화면 보드 ----------
DISP_D = 35.0         # 둥근 보드 지름                         # 실측
DISP_TOTAL = 45.0     # 둥근 쪽 끝 ~ 사각형 꼬리 끝 전체 길이  # 실측
TAB_W = 22.5          # 사각형 꼬리 폭 (2cm 조금 넘음)         # 실측(대략)
BOARD_T = 1.6         # 기판 두께
FRONT_H = 2.6         # 기판 윗면 ~ 유리 윗면                  # 추정
GLASS_D = 34.2        # 유리 지름                              # 추정
WINDOW_D = 33.0       # 케이스 앞 창 지름 (보이는 화면 32.4)
BACK_COMP = 1.0       # 기판 뒷면 부품 높이 (저항 등)           # 추정
HOLE_D = 2.5          # 꼬리 고정 구멍 지름                     # 추정
HOLE_FROM_END = 6.2   # 구멍 중심 ~ 꼬리 끝                     # 추정
HOLE_FROM_SIDE = 2.3  # 구멍 중심 ~ 꼬리 옆                     # 추정
HDR_FROM_END = 2.0    # 핀 줄 중심 ~ 꼬리 끝                    # 추정
HDR_PINS = 7          # VCC GND SCL SDA DC CS RST
HDR_PLASTIC = 2.5     # 핀 검은 플라스틱 높이
PIN_LEN = 6.3         # 플라스틱 밖으로 나온 핀 길이           # 추정

# ---------- 진동모터 (동전형 10 x 3 mm) ----------
MOTOR_D = 10.0
MOTOR_T = 3.0
MOTOR_SINK = 2.6      # 칸 깊이. 모터가 0.4mm 피부 쪽으로 나와 잘 닿음

# ---------- 줄 ----------
WRIST_C = 160.0       # 손목 둘레 (mm). 기본 16cm, 구멍으로 145~175 조절
STRAP_W = 20.0
STRAP_T = 2.2
PEG_AT = 53.0         # 새끼 쪽 줄의 잠금 기둥 위치 (케이스 중심에서)
R_END = 60.0          # 새끼 쪽 줄 끝
HOLE_PITCH = 6.0
HOLE_N = 6
L_HOLE_D = 3.6        # 엄지 쪽 줄 구멍
THUMB_AT = 40.0       # 엄지 쪽 모터 (케이스 중심에서 줄 따라)
PALM_AT = 75.0        # 손바닥 쪽 모터
PINKY_AT = 40.0       # 새끼 쪽 모터

# ---------- 케이스 ----------
WALL = 1.6
CLR = 0.3
LIP = 1.0             # 앞 테두리 두께
FLOOR_MIN = 1.2       # 맨 아래 바닥 최소 두께
GROOVE_W, GROOVE_Y = 2.0, 8.0   # 선 홈 (팔꿈치 쪽 가장자리)

SEG = 128
OUT = Path(__file__).resolve().parent
TAB_LEN = DISP_TOTAL - DISP_D / 2          # 둥근 중심 ~ 꼬리 끝


def box(x0, x1, y0, y1, z0, z1):
    return mf.Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def cyl(x, y, z0, z1, d, d2=None, seg=SEG):
    r2 = (d2 if d2 is not None else d) / 2
    return mf.Manifold.cylinder(z1 - z0, d / 2, r2, seg).translate([x, y, z0])


def outline(z0, z1, grow):
    """보드 모양(원 + 꼬리)을 grow만큼 키운 기둥."""
    c = cyl(0, 0, z0, z1, DISP_D + 2 * grow)
    t = box(-TAB_W / 2 - grow, TAB_W / 2 + grow, 0, TAB_LEN + grow, z0, z1)
    return c + t


def build(bent):
    roof = MOTOR_SINK + 0.8                         # 손등 모터 칸 위 지붕
    hdr_depth = HDR_PLASTIC + 0.6 if bent else HDR_PLASTIC + PIN_LEN
    bb = max(roof + BACK_COMP, FLOOR_MIN + hdr_depth + 0.3)   # 기판 뒷면 높이
    glass_top = bb + BOARD_T + FRONT_H
    top = glass_top + LIP

    # ---- 몸체 ----
    body = outline(0, top, WALL + CLR)
    rx = R_END
    # 엄지 쪽 줄은 구멍 범위 끝까지
    l_end = -(WRIST_C - PEG_AT) - HOLE_PITCH * (HOLE_N // 2) - 8
    straps = box(l_end, rx, -STRAP_W / 2, STRAP_W / 2, 0, STRAP_T)
    straps += cyl(l_end, 0, 0, STRAP_T, STRAP_W) + cyl(rx, 0, 0, STRAP_T, STRAP_W)
    body += straps
    pod_d = MOTOR_D + 3.0
    pods_x = (-THUMB_AT, -PALM_AT, PINKY_AT)
    for x in pods_x:
        body += cyl(x, 0, 0, MOTOR_SINK + 0.8, pod_d)
    # 잠금 기둥 (새끼 쪽 줄 위)
    peg = cyl(PEG_AT, 0, STRAP_T - 0.1, STRAP_T + STRAP_T + 0.2, 3.4)
    peg += cyl(PEG_AT, 0, STRAP_T * 2 + 0.2, STRAP_T * 2 + 1.0, 3.4, 5.0)
    peg += cyl(PEG_AT, 0, STRAP_T * 2 + 1.0, STRAP_T * 2 + 1.6, 5.0)

    # ---- 빼낼 것 ----
    cut = outline(bb, glass_top + 0.05, CLR)                           # 보드 + 유리 자리
    cut += cyl(0, 0, glass_top - 0.1, top + 1, WINDOW_D)               # 앞 창
    cut += box(-TAB_W / 2 + LIP, TAB_W / 2 - LIP, DISP_D / 2 - 2,      # 꼬리 위는 열어 둠
               TAB_LEN - LIP, bb + BOARD_T - 0.1, top + 1)
    # 기판 밑 부품 공간 (가장자리 1.5mm는 받침으로 남김)
    cut += cyl(0, 0, roof, bb + 0.05, DISP_D - 3)
    cut += box(-7, 7, 0, TAB_LEN - HDR_FROM_END - 1.5, roof, bb + 0.05)
    # 핀 자리 + 팔꿈치 쪽으로 나가는 구멍
    hw = HDR_PINS * 2.54 / 2 + 0.6
    hy = TAB_LEN - HDR_FROM_END
    hz0 = bb - hdr_depth - 0.3
    cut += box(-hw, hw, hy - 2.0, TAB_LEN + WALL + CLR + 1, hz0, bb + 0.05)
    cut += box(-7, 7, 0, hy, min(hz0, roof), bb + 0.05)               # 부품 공간과 연결
    # 진동모터 칸 (피부 쪽으로 열림)
    cut += cyl(0, 0, -1, MOTOR_SINK, MOTOR_D + 0.4)
    cut += box(-1.2, 1.2, 3.0, 8.0, 1.0, roof + 0.1)                   # 손등 모터 선 → 위로
    for x in pods_x:
        cut += cyl(x, 0, -1, MOTOR_SINK, MOTOR_D + 0.4)
        cut += box(x - 1.0, x + 1.0, MOTOR_D / 2 - 1, GROOVE_Y, 1.0, MOTOR_SINK)  # 칸 → 홈
    # 줄 바깥면 선 홈 → 케이스 안으로
    g0, g1 = GROOVE_Y - GROOVE_W / 2, GROOVE_Y + GROOVE_W / 2
    cut += box(-PALM_AT - 1, -17.0, g0, g1, STRAP_T - 1.0, STRAP_T + 5)
    cut += box(17.0, PINKY_AT + 1, g0, g1, STRAP_T - 1.0, STRAP_T + 5)
    cut += box(-18.5, 18.5, g0, g1, STRAP_T - 1.0, roof + 0.2)             # 케이스 바닥 속 통로
    cut += box(-1.2, 1.2, g0, hy - 2.0, STRAP_T - 1.0, roof + 0.2)
    # 엄지 쪽 줄 잠금 구멍
    for k in range(HOLE_N):
        hx = -(WRIST_C - PEG_AT) + (k - (HOLE_N - 1) / 2) * HOLE_PITCH
        cut += cyl(hx, 0, -1, STRAP_T + 1, L_HOLE_D, seg=40)

    band = body - cut
    # 꼬리 고정 구멍에 들어가는 작은 기둥 2개
    for sx in (-1, 1):
        px = sx * (TAB_W / 2 - HOLE_FROM_SIDE)
        py = TAB_LEN - HOLE_FROM_END
        band += cyl(px, py, bb - 0.1, bb + BOARD_T + 0.3, HOLE_D - 0.4, seg=32)
    band += peg
    info = dict(bb=bb, top=top, l_end=l_end)
    return band, info


def save_stl(m, path):
    mesh = m.to_mesh()
    v = np.asarray(mesh.vert_properties)[:, :3]
    f = np.asarray(mesh.tri_verts)
    tri = v[f]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    dt = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec = np.zeros(len(f), dtype=dt)
    rec["n"], rec["v"] = n, tri
    with open(path, "wb") as fh:
        fh.write(b"wrist_band".ljust(80, b" "))
        fh.write(np.uint32(len(f)).tobytes())
        fh.write(rec.tobytes())
    return v, f


def preview(parts, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    plt.rcParams["font.family"] = "Malgun Gothic"
    plt.rcParams["axes.unicode_minus"] = False

    fig = plt.figure(figsize=(15, 9), dpi=110)
    views = [
        ((90, -90), "위에서 (화면 쪽)", (-140, 70), (-30, 40), "bent"),
        ((-90, -90), "아래에서 (피부 쪽, 모터 칸 4개)", (-140, 70), (-30, 40), "bent"),
        ((30, -60), "화면 케이스 확대 (핀 눕힌 판)", (-30, 30), (-25, 35), "bent"),
        ((30, -60), "화면 케이스 확대 (핀 곧은 판)", (-30, 30), (-25, 35), "straight"),
    ]
    for i, (el_az, title, xl, yl, key) in enumerate(views, 1):
        ax = fig.add_subplot(2, 2, i, projection="3d")
        vv, ff = parts[key]
        ax.add_collection3d(Poly3DCollection(vv[ff], facecolor="#9FE1CB", edgecolor="#0F6E56", linewidths=0.05))
        ax.set_xlim(*xl); ax.set_ylim(*yl); ax.set_zlim(-2, 18)
        ax.set_box_aspect((xl[1] - xl[0], yl[1] - yl[0], 20))
        ax.view_init(*el_az)
        ax.set_title(title)
        ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path)


if __name__ == "__main__":
    parts = {}
    for name, bent in (("bent", True), ("straight", False)):
        band, info = build(bent)
        v, f = save_stl(band, OUT / f"wrist_band_pins_{name}.stl")
        parts[name] = (v, f)
        print(f"[{name}] 상태 {band.status()}, 부피 {band.volume() / 1000:.1f} cm3, "
              f"케이스 높이 {info['top']:.1f} mm, 줄 전체 길이 {R_END + STRAP_W / 2 - info['l_end'] + STRAP_W / 2:.0f} mm")
    preview(parts, OUT / "wrist_band_preview.png")
    print("저장:", OUT)
