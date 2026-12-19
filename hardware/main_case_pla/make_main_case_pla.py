"""PLA 전용 삼두 벨크로 걸이형 메인보드(6×8cm) + 배터리(803040 1000mAh) 일체형 케이스.
================================================================================
핵심 설계 (TPU 밴드 완전 제거 → PLA 최적화 & 소켓·전선 간섭 0%):
  1. 상면 100% 개방 + 좌·우·하단 ㄷ자 슬라이드 레일 홈 (보드 가장자리 2.0 mm만 물림)
     → 기판 위 소켓·점퍼선·ESP32 높이와 무관하게 서랍처럼 +Y 쪽에서 쓱 밀어 넣어 장착!
  2. 상단(+Y) PLA 캔틸레버 스냅 걸쇠 2개 (두께 1.4 mm × 길이 20.5 mm → 굽힘 변형률 0.65%)
     → PLA 탄성 한계(1.8%)의 1/3 이하라 부러지지 않고 '딸깍' 잠김/해제!
  3. 우측(+X) 센서 배선 벽 중앙 42 mm 구간의 상단 레일 턱을 완전 제거 → IMU·FSR·EMG 전선 꺾임 0%!
  4. 좌측(-X) 803040/103040(1000mAh) 배터리 슬라이드 포켓 + 상단 PLA 스냅 걸쇠 1개 (같은 +Y 투입)
     → 부드러운 리튬폴리머 파우치 압박 0%, 상단 창문으로 배부름 육안 점검 & JST-PH 전선 직결!
  5. 밑면 삼두 벨크로 고리 2개: 2D 프로파일 단일 압출 + 두께 3.6 mm + 45° 양측 뿌리 보강(Gusset)!

실행:
    uv run --no-project --with manifold3d --with numpy --with matplotlib python hardware/main_case_pla/make_main_case_pla.py

생성 파일 (hardware/main_case_pla/):
    pla_triceps_case_hook_clip.stl    개방형 C-고리 2개 (벨크로에 쓱 걸어 탈착, 3.6mm PLA 강화)
    pla_triceps_case_closed_loop.stl  [PLA 추천] 폐쇄형 벨트 루프 2개 (파손 걱정 0%, 최강 내구성)
    pla_triceps_case_preview.png      6면 3D 프리뷰
"""

from __future__ import annotations

from pathlib import Path
from typing import Tuple
import manifold3d as mf
import numpy as np

# ═══════════════════════════════════════════════════════════════════════════
# 1. 실측 치수 & PLA 공차 (mm)
# ═══════════════════════════════════════════════════════════════════════════
# 6x8 cm 퍼프보드 (표준 60.0 x 80.0 x 1.6 mm, 절단 공차 ±1.0 mm 반영)
PCB_W = 60.5
PCB_L = 81.0
PCB_T = 1.6

# PLA 슬라이드 레일 공차 (단단한 PLA 끼임 방지 여유)
SLIDE_CLR_XY = 0.65          # 좌우 각 +0.65 mm (슬롯 내부 폭 61.8 mm)
SLIDE_CLR_Z = 0.6            # 슬롯 높이 = 1.6 + 0.6 = 2.2 mm
RAIL_OVERHANG = 2.0          # 보드 외곽 빈 여백(3.3 mm) 중 2.0 mm만 살짝 물림

POCKET_W = PCB_W + 2 * SLIDE_CLR_XY   # 61.8 mm
POCKET_L = PCB_L + 1.4                # 82.4 mm

FLOOR_T = 2.4                # PLA 바닥 두께
SOLDER_GAP = 4.2             # 뒷면 납땜 다리/점퍼선 여유 공간
PCB_Z0 = FLOOR_T + SOLDER_GAP         # 6.6 mm (기판 아랫면)
PCB_Z1 = PCB_Z0 + PCB_T               # 8.2 mm (기판 윗면)
SLOT_Z1 = PCB_Z0 + PCB_T + SLIDE_CLR_Z  # 8.8 mm (레일 홈 윗면)
RAIL_TOP_Z = SLOT_Z1 + 2.2            # 11.0 mm (상단 레일 턱 두께 2.2 mm)

WALL_T = 2.6                 # PLA 외벽 두께

# 좌측(-X) 배터리 포켓 (803040 1000mAh: 30.0 x 40.0 x 8.0 mm + PCM ~30.5 x 42.5 x 8.5 mm)
BAT_IN_W = 32.2              # X 폭 (+1.7 mm 여유)
BAT_IN_L = 45.0              # Y 길이
BAT_IN_H = 11.2              # Z 높이 (803040 / 103040 모두 무압박 수납)
BAT_WALL = 2.4
BAT_Y_CENTER = 10.0          # 상단 JST-PH / 스위치 쪽 배치

# 밑면 삼두 벨크로 걸이 고리 (PLA 강화 규격)
HOOK_N_X = (-23.0, 19.0)     # 메인보드 바닥(-33.5..+33.5) 안쪽 100% 안착 + 배터리 무게중심 보정
HOOK_W = 18.0                # X 폭 (좌: -32..-14, 우: +10..+28 → 중앙 슬롯 -7.5..+7.5와 완전 분리)
STRAP_SLOT_Y = 32.0          # 20 / 25 / 30 mm 벨크로 팔찌 호환
STRAP_GAP_Z = 4.6            # 겹친 벨크로 두께 여유 (PLA 강성 고려 4.6 mm)
HOOK_T = 3.6                 # PLA 강화 두께 3.6 mm
HOOK_NECK_Y = 7.0            # 뿌리 기둥 길이
HOOK_LIP_Z = 0.9             # 완만한 걸림턱 (입구 3.7 mm 확보 → PLA 부러짐 없이 장착)

SEG = 48
OUT = Path(__file__).resolve().parent


def box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> mf.Manifold:
    return mf.Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def rbox(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, r: float) -> mf.Manifold:
    r = min(r, (x1 - x0) / 2 - 0.05, (y1 - y0) / 2 - 0.05)
    h = z1 - z0
    if r <= 0.05:
        return box(x0, x1, y0, y1, z0, z1)
    res = box(x0 + r, x1 - r, y0, y1, z0, z1) + box(x0, x1, y0 + r, y1 - r, z0, z1)
    for cx in (x0 + r, x1 - r):
        for cy in (y0 + r, y1 - r):
            res += mf.Manifold.cylinder(h, r, r, SEG).translate([cx, cy, z0])
    return res


def ensure_ccw(pts: list[Tuple[float, float]]) -> list[Tuple[float, float]]:
    area2 = sum(
        pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
        for i in range(len(pts))
    )
    return pts if area2 > 0 else list(reversed(pts))


def prism_yz(
    x0: float,
    x1: float,
    outer_yz: list[Tuple[float, float]],
    hole_yz: list[Tuple[float, float]] | None = None,
) -> mf.Manifold:
    """YZ 평면 다각형(옵션 구멍 포함)을 X=[x0, x1]로 단일 압출 (동일평면 boolean 크래시 0%)."""
    cs = mf.CrossSection([ensure_ccw(outer_yz)])
    if hole_yz is not None:
        cs = cs - mf.CrossSection([ensure_ccw(hole_yz)])
    m = mf.Manifold.extrude(cs, x1 - x0)
    # CrossSection (u=y, v=z), extrude w in [0, dx] -> rotate [90, 0, 90] maps (u,v,w) -> (w,u,v)
    return m.rotate([90, 0, 90]).translate([x0, 0, 0])


def build_pla_case(hook_style: str = "hook_clip") -> Tuple[mf.Manifold, dict]:
    mx0 = -POCKET_W / 2 - WALL_T       # -33.5 mm
    mx1 = POCKET_W / 2 + WALL_T        # +33.5 mm
    my0 = -POCKET_L / 2 - WALL_T       # -43.8 mm
    my1 = POCKET_L / 2 + 7.3           # +48.5 mm (+Y 앞쪽 PLA 스냅 걸쇠 + 손가락 탭 공간)

    # 1) 메인 퍼프보드 트레이 외곽 (높이 11.0 mm, 상면 100% 개방!)
    main_shell = rbox(mx0, mx1, my0, my1, 0.0, RAIL_TOP_Z, r=3.0)

    # 2) 좌측 일체형 배터리 슬라이드 포켓 (+Y 앞쪽 투입 방식)
    bx1 = mx0 + WALL_T                 # -30.9 mm (메인 좌벽과 완전 결합)
    bx0 = mx0 - BAT_IN_W - BAT_WALL    # -68.1 mm
    by0 = BAT_Y_CENTER - BAT_IN_L / 2 - BAT_WALL  # -14.9 mm
    by1 = BAT_Y_CENTER + BAT_IN_L / 2 + 5.5       # +38.0 mm (+Y 배터리 스냅 쐐기 여유)
    bat_top_z = FLOOR_T + BAT_IN_H + 2.2          # 15.8 mm (배터리 상단 지붕 2.2 mm)
    bat_shell = rbox(bx0, bx1, by0, by1, 0.0, bat_top_z, r=3.0)
    # 연결부 보강 브리지 (바닥 ~ 레일 높이까지 튼튼하게 접합)
    gusset = box(mx0 - 3.5, mx0 + 1.5, by0 - 2.0, by1 + 1.0, 0.0, FLOOR_T + 3.5)

    body = main_shell + bat_shell + gusset

    # 3) 밑면 삼두 벨크로 걸이 고리 2개 — 단일 2D 프로파일 압출 (파손 방지 45° 보강!)
    y_slot_top = STRAP_SLOT_Y / 2                  # +16.0
    y_slot_bot = -STRAP_SLOT_Y / 2                 # -16.0
    y_neck_out = y_slot_top + HOOK_NECK_Y          # +23.0
    y_foot_out = y_slot_bot - HOOK_NECK_Y          # -23.0
    y_top_gus = y_neck_out + 4.5                   # +27.5
    y_bot_gus = y_foot_out - 4.5                   # -27.5
    z_gap = -STRAP_GAP_Z                           # -4.6
    z_bot = -(STRAP_GAP_Z + HOOK_T)                # -8.2

    hooks = mf.Manifold()
    for hx in HOOK_N_X:
        hx0, hx1 = hx - HOOK_W / 2, hx + HOOK_W / 2
        if hook_style == "closed_loop":
            outer = [
                (y_top_gus, 0.8),
                (y_top_gus, 0.0),
                (y_neck_out, -4.5),
                (y_neck_out, z_bot + 1.4),
                (y_neck_out - 1.4, z_bot),
                (y_foot_out + 1.4, z_bot),
                (y_foot_out, z_bot + 1.4),
                (y_foot_out, -4.5),
                (y_bot_gus, 0.0),
                (y_bot_gus, 0.8),
            ]
            # 직사각형 벨크로 통과 구멍 (모서리 1mm 챔퍼로 스트랩 마모 방지)
            hole = [
                (y_slot_top, 0.0),
                (y_slot_top, z_gap + 0.8),
                (y_slot_top - 0.8, z_gap),
                (y_slot_bot + 0.8, z_gap),
                (y_slot_bot, z_gap + 0.8),
                (y_slot_bot, 0.0),
            ]
            hooks += prism_yz(hx0, hx1, outer, hole)
        else:
            # 개방형 C-고리 (45° 상단 보강 + 완만한 끝단 걸림턱 + 입구 3.7 mm 여유)
            outer = [
                (y_top_gus, 0.8),
                (y_top_gus, 0.0),
                (y_neck_out, -4.5),
                (y_neck_out, z_bot + 1.4),
                (y_neck_out - 1.4, z_bot),
                (y_slot_bot - 3.2, z_bot),
                (y_slot_bot - 4.8, z_bot + 1.6),
                (y_slot_bot - 4.8, z_gap + 0.3),
                (y_slot_bot - 2.6, z_gap + HOOK_LIP_Z),
                (y_slot_bot, z_gap),
                (y_slot_top - 0.8, z_gap),
                (y_slot_top, z_gap + 0.8),
                (y_slot_top, 0.8),
            ]
            hooks += prism_yz(hx0, hx1, outer)

    body += hooks

    # 4) 내부 포켓 & 슬라이드 레일 홈 절삭
    cut = mf.Manifold()

    # 4-1. 상면 100% 개방 창 (가장자리 2.0 mm 레일 턱만 남기고 위쪽 전부 뚫음!)
    open_x0 = -POCKET_W / 2 + RAIL_OVERHANG        # -28.9
    open_x1 = POCKET_W / 2 - RAIL_OVERHANG         # +28.9
    open_y0 = -POCKET_L / 2 + RAIL_OVERHANG        # -39.2
    cut += box(open_x0, open_x1, open_y0, my1 + 2.0, PCB_Z0, RAIL_TOP_Z + 3.0)

    # 4-2. ㄷ자 슬라이드 레일 홈 (Z = 6.6..8.8 mm, +Y 입구까지 쭉 관통!)
    cut += box(-POCKET_W / 2, POCKET_W / 2, -POCKET_L / 2, my1 + 2.0, PCB_Z0, SLOT_Z1)

    # 4-3. 퍼프보드 뒷면 납땜 여유 공간 (좌·우·하단 3.2 mm 받침 레일 유지, +Y 앞쪽은 완전 개방!)
    cut += rbox(-POCKET_W / 2 + 3.2, POCKET_W / 2 - 3.2,
                -POCKET_L / 2 + 3.2, my1 + 2.0,
                FLOOR_T, PCB_Z0 + 0.5, r=2.0)

    # 4-4. 바닥 중앙 통풍/경량 슬롯 (고리 뿌리 X=-32..-14, +10..+28과 100% 분리!)
    cut += rbox(-7.5, 7.5, -24.0, 22.0, -0.5, FLOOR_T + 0.5, r=3.0)

    # 4-5. +Y 앞쪽 입구 상단 턱 제거 (Y > POCKET_L/2 + 0.2 구간을 완전히 열어 보드 진입 & USB 접근 용이!)
    cut += box(-POCKET_W / 2 - 0.5, POCKET_W / 2 + 0.5,
               POCKET_L / 2 + 0.2, my1 + 2.0,
               SLOT_Z1 - 0.1, RAIL_TOP_Z + 3.0)

    # 4-6. 우측(+X) 센서 배선(IMU·FSR·EMG)용 중앙 42 mm 상단 레일 턱 완전 개방!
    # → 보드 상단/하단 20 mm씩 레일이 잡아주면서도 우측 소켓·점퍼선 간섭 0%!
    cut += box(open_x1 - 0.5, mx1 + 1.0, -20.0, 22.0, PCB_Z1 + 0.2, RAIL_TOP_Z + 3.0)

    # 4-7. 좌측(-X) 배터리 슬라이드 포켓 내부 절삭 (+Y 앞쪽 투입 + 상단 점검/전선 창문)
    bi_x0, bi_x1 = bx0 + BAT_WALL, mx0             # -65.7 .. -33.5 (폭 32.2 mm)
    bi_y0 = by0 + BAT_WALL                         # -12.5
    bi_y1 = bi_y0 + BAT_IN_L                       # +32.5 (길이 45.0 mm)
    # 배터리 내부 공간 (+Y 끝까지 관통 → +Y에서 서랍처럼 쓱 삽입!)
    cut += box(bi_x0, bi_x1, bi_y0, by1 + 2.0, FLOOR_T, FLOOR_T + BAT_IN_H)
    # 배터리 +Y 앞쪽 지붕 5.5 mm 제거 (스냅 쐐기 & 손끝 삽입 공간)
    cut += box(bi_x0 - 0.5, bi_x1 + 0.5, bi_y1 + 0.2, by1 + 2.0, FLOOR_T + BAT_IN_H - 0.2, bat_top_z + 2.0)
    # 배터리 상단 지붕 점검 창 (배터리 부풀음 확인 + 무게 절감 + 양쪽 4.5 mm 지붕 띠 유지)
    cut += rbox(bi_x0 + 4.5, bi_x1 - 4.5, bi_y0 + 6.0, bi_y1 - 4.0,
                FLOOR_T + BAT_IN_H - 0.5, bat_top_z + 2.0, r=3.0)
    # 배터리 → 메인보드(JST-PH / 스위치) 전선 통과 홈 (+Y 상단 공유벽 절삭)
    cut += box(mx0 - 1.0, mx0 + WALL_T + 1.0, bi_y1 - 10.0, bi_y1 + 2.0, PCB_Z1, bat_top_z + 2.0)
    # 배터리 바닥 통풍/밀어내기 슬롯 (좌측 고리 및 +Y 배터리 스냅혀 뿌리 Y=+19.5와 7mm 이상 완전 분리!)
    cut += rbox(bi_x0 + 6.0, bi_x1 - 6.0, bi_y0 + 7.5, bi_y1 - 20.0, -0.5, FLOOR_T + 0.5, r=3.5)

    shell = body - cut

    # 5) 메인보드 +Y 앞쪽 PLA 캔틸레버 스냅 걸쇠 2개 (두께 1.4 mm × 길이 20.5 mm → 변형률 0.65%!)
    # 고리 보강부(Y<=27.5) 뒤쪽 Y=28.0부터 시작하여 독립 판스프링으로 자유롭게 아래로 휘어짐!
    snap_tabs = mf.Manifold()
    tongue_y0 = 28.0
    for sx in (-20.0, 20.0):
        ax0, ax1 = sx - 4.0, sx + 4.0
        # 5-1. 좌·우 절개 슬롯(폭 1.6 mm)으로 독립 혀(Tongue) 분리
        shell -= box(ax0 - 1.6, ax0, tongue_y0, my1 + 1.0, -0.5, PCB_Z0 + 0.5)
        shell -= box(ax1, ax1 + 1.6, tongue_y0, my1 + 1.0, -0.5, PCB_Z0 + 0.5)
        # 5-2. 혀 아랫면 1.0 mm 깎아내어 PLA 탄성 최적 두께 1.4 mm (Z = 1.0..2.4) 구현!
        shell -= box(ax0 - 0.2, ax1 + 0.2, tongue_y0, my1 + 1.0, -0.5, 1.0)
        # 5-3. 끝단 걸림 쐐기 (보드 진입 시 경사면 따라 1.3 mm 아래로 눌렸다가 '딸깍' 잠김!)
        # 진입 경사 시작 Z=6.2 (< PCB_Z0=6.6) → 잠금 턱 Z=7.9 (PCB 두께 1.6 중 1.3 mm 걸림!)
        wedge = prism_yz(ax0, ax1, [
            (POCKET_L / 2 + 0.3, 2.2),
            (my1 - 1.0, 2.2),
            (my1 - 1.0, PCB_Z0 - 0.4),   # Z = 6.2 mm (보드 밑면이 부드럽게 올라탐)
            (POCKET_L / 2 + 0.3, PCB_Z0 + 1.3),  # Z = 7.9 mm (수직 잠금벽!)
        ])
        snap_tabs += wedge

    # 6) 배터리 포켓 +Y 앞쪽 PLA 캔틸레버 스냅 걸쇠 1개 (두께 1.4 mm × 길이 18.5 mm → 변형률 0.92%)
    bat_cx = (bi_x0 + bi_x1) / 2
    bat_ty0 = bi_y1 - 13.0   # +19.5 (배터리 슬롯 끝 Y=+12.5로부터 7.0 mm 통짜 바닥 연결!)
    shell -= box(bat_cx - 5.6, bat_cx - 4.0, bat_ty0, by1 + 1.0, -0.5, FLOOR_T + 1.0)
    shell -= box(bat_cx + 4.0, bat_cx + 5.6, bat_ty0, by1 + 1.0, -0.5, FLOOR_T + 1.0)
    shell -= box(bat_cx - 4.2, bat_cx + 4.2, bat_ty0, by1 + 1.0, -0.5, 1.0)
    bat_wedge = prism_yz(bat_cx - 4.0, bat_cx + 4.0, [
        (bi_y1 + 0.3, 2.2),
        (by1 - 0.8, 2.2),
        (by1 - 0.8, FLOOR_T + 0.2),
        (bi_y1 + 0.3, FLOOR_T + 1.5),   # 배터리 앞면 1.5 mm 턱으로 잠금 (탈착 시 손으로 누름)
    ])
    snap_tabs += bat_wedge

    shell += snap_tabs

    # Z=0 바닥 정규화
    shell = shell.translate([0.0, 0.0, -z_bot])

    info = {
        "style": hook_style,
        "overall_x_mm": round(mx1 - bx0, 1),
        "overall_y_mm": round(my1 - my0, 1),
        "overall_z_mm": round(bat_top_z - z_bot, 1),
        "pcb_slot_mm": (POCKET_W, POCKET_L, round(PCB_T + SLIDE_CLR_Z, 1)),
        "bat_pocket_mm": (BAT_IN_W, BAT_IN_L, BAT_IN_H),
        "solder_clearance_mm": SOLDER_GAP,
        "strap_slot_mm": (STRAP_SLOT_Y, STRAP_GAP_Z),
        "volume_cm3": round(shell.volume() / 1000.0, 1),
    }
    return shell, info


def save_stl(m: mf.Manifold, path: Path, tag: str):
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
        fh.write(tag.encode("ascii").ljust(80, b" "))
        fh.write(np.uint32(len(f)).tobytes())
        fh.write(rec.tobytes())
    return v, f


def render_preview(meshes: dict, infos: dict, out_png: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    plt.rcParams["font.family"] = "Malgun Gothic"
    plt.rcParams["axes.unicode_minus"] = False

    fig = plt.figure(figsize=(16, 10.5), dpi=130)
    fig.patch.set_facecolor("#f8fafc")

    v_h, f_h = meshes["hook_clip"]
    v_l, f_l = meshes["closed_loop"]
    inf = infos["hook_clip"]

    xmin, xmax = v_h[:, 0].min() - 4, v_h[:, 0].max() + 4
    ymin, ymax = v_h[:, 1].min() - 4, v_h[:, 1].max() + 4
    zmin, zmax = -2, v_h[:, 2].max() + 4

    views = [
        ((32, -52),  "① 등각 상면 (상면 100% 개방! 좌·우 슬라이드 레일 + 우측 센서배선 절개)", v_h, f_h, "#93c5fd", "#1d4ed8"),
        ((28, 38),   "② 등각 앞쪽 입구 (+Y 서랍 투입구 · PLA 스냅 쐐기 2개 + 배터리 스냅)",   v_h, f_h, "#6ee7b7", "#047857"),
        ((90, -90),  "③ 정면 위에서 (좌: 803040 슬라이드 포켓 / 우: 6×8cm 슬라이드 트레이)",  v_h, f_h, "#93c5fd", "#1d4ed8"),
        ((-90, -90), "④ 정면 아래에서 (삼두 접촉면 · 3.6mm PLA 강화 고리 2개 · 1.4mm 스냅혀)", v_h, f_h, "#fca5a5", "#b91c1c"),
        ((8, -10),   "⑤ 측면도 (PLA 3.6mm C-고리 + 45° 보강 + 우측 배선 절개)",            v_h, f_h, "#fde68a", "#b45309"),
        ((-28, 130), "⑥ [PLA 최강 추천] 폐쇄형 벨트 루프 버전 (closed_loop.stl)",             v_l, f_l, "#c4b5fd", "#5b21b6"),
    ]

    for idx, (el_az, title, vv, ff, fc, ec) in enumerate(views, 1):
        ax = fig.add_subplot(2, 3, idx, projection="3d")
        ax.set_facecolor("#ffffff")
        ax.add_collection3d(Poly3DCollection(vv[ff], facecolor=fc, edgecolor=ec, linewidths=0.07, alpha=0.96))
        ax.set_xlim(xmin, xmax); ax.set_ylim(ymin, ymax); ax.set_zlim(zmin, zmax)
        ax.set_box_aspect((xmax - xmin, ymax - ymin, (zmax - zmin) * 1.2))
        ax.view_init(*el_az)
        ax.set_title(title, fontsize=10, fontweight="bold", pad=6)
        ax.set_axis_off()

    fig.suptitle(
        f"Synchronizing Hands — PLA 전용 삼두 벨크로 걸이형 케이스 (상면 100% 개방 · 소켓/전선 간섭 0%)\n"
        f"전체 {inf['overall_x_mm']}×{inf['overall_y_mm']}×{inf['overall_z_mm']} mm  |  "
        f"퍼프보드 슬라이드 홈 {inf['pcb_slot_mm'][0]}×{inf['pcb_slot_mm'][1]}×{inf['pcb_slot_mm'][2]} mm (납땜유격 {inf['solder_clearance_mm']}mm)  |  "
        f"배터리 포켓 {inf['bat_pocket_mm'][0]}×{inf['bat_pocket_mm'][1]}×{inf['bat_pocket_mm'][2]} mm",
        fontsize=12, fontweight="bold", y=0.98
    )
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(out_png)
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    meshes, infos = {}, {}
    for style in ("hook_clip", "closed_loop"):
        m, info = build_pla_case(style)
        assert m.status() == mf.Error.NoError, f"Non-manifold mesh in {style}: {m.status()}"
        parts = m.decompose()
        assert len(parts) == 1, f"Detached components in {style}: {len(parts)}"
        stl_path = OUT / f"pla_triceps_case_{style}.stl"
        v, f = save_stl(m, stl_path, f"pla_triceps_case_{style}")
        meshes[style] = (v, f)
        infos[style] = info
        print(f"[{style}] OK ({m.status()}) | {info['overall_x_mm']}x{info['overall_y_mm']}x{info['overall_z_mm']} mm | "
              f"vol={info['volume_cm3']} cm3 | tris={len(f)} -> {stl_path.name}", flush=True)

    preview_path = OUT / "pla_triceps_case_preview.png"
    render_preview(meshes, infos, preview_path)
    print("PREVIEW SAVED:", preview_path, flush=True)


if __name__ == "__main__":
    main()
