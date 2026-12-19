"""TPU 삼두 벨크로 걸이형 메인보드(6×8cm 퍼프보드) + 배터리(803040 1000mAh) 일체형 케이스.

실행 (프로젝트 폴더에서):
    uv run --no-project --with manifold3d --with numpy --with matplotlib python hardware/main_case/make_main_case.py

생성 결과 (hardware/main_case/):
    triceps_case_hook_clip.stl    [추천] 밑면 개방형 C-고리 2개 (이탈방지 턱 포함 — 벨크로 팔찌에 쓱 걸어서 장착)
    triceps_case_closed_loop.stl  [보너스] 밑면 폐쇄형 루프 2개 (벨크로 줄을 통과시켜 완전 고정)
    triceps_case_preview.png      6면 다각도 + 단면도 3D 프리뷰

권장 3D 프린팅 설정 (TPU 95A):
    - 출력 자세: 케이스 바닥면(Z=0)이 베드에 닿게 기본 자세 또는 세로(상/하단) 세우기
      * hook_clip: 고리 하부 최소 트리 서포트(터칭 빌드플레이트) 권장
    - 노즐 0.4 mm / 레이어 0.2 mm / 외벽 3줄(1.2 mm) / 인필 20~25% 자이로이드
    - 100% 워터타이트(Manifold) 메쉬 자동 검증 포함

좌표계 (단위: mm):
    - X: 가로 (메인보드 중심 X=0, 우측 +X = 센서 선 출구, 좌측 -X = 일체형 배터리 포켓)
    - Y: 세로 (팔 길이 방향: +Y = 어깨/USB 상단, -Y = 팔꿈치 하단)
    - Z: 높이 (Z=0 = 본체 바닥면, +Z = 위쪽 개방면, -Z = 밑면 삼두 벨크로 걸이 고리)
"""

from __future__ import annotations

from pathlib import Path
import manifold3d as mf
import numpy as np

# ═══════════════════════════════════════════════════════════════════════════
# 1. 실측 치수 (mm) — 수정 시 전체 모델 자동 반영
# ═══════════════════════════════════════════════════════════════════════════
# 메인 퍼프보드 (표준 6x8 cm = 60.0 x 80.0 x 1.6 mm, 절단 공차 ±1 mm 반영)
PCB_W = 60.5          # 실측 가로 (~6 cm)
PCB_L = 81.0          # 실측 세로 (8 cm 조금 넘음)
PCB_T = 1.6           # 표준 FR-4 기판 두께
PCB_CLR = 0.75        # 양쪽 합 1.5 mm 여유 (TPU 스냅인 최적 공차)

POCKET_W = PCB_W + 2 * PCB_CLR   # 62.0 mm
POCKET_L = PCB_L + 2 * PCB_CLR   # 82.5 mm

# 본체 벽 & 바닥 & 납땜 유격
FLOOR_T = 2.2         # 본체 바닥 두께 (TPU 강성 확보)
SOLDER_GAP = 3.8      # 퍼프보드 뒷면 납땜 다리/점퍼선 여유 공간
LEDGE_W = 3.2         # 퍼프보드 네 변을 받치는 내부 턱 폭
PCB_Z0 = FLOOR_T + SOLDER_GAP          # 6.0 mm (기판 아랫면 높이)
PCB_Z1 = PCB_Z0 + PCB_T                # 7.6 mm (기판 윗면 높이)

BAND_CLEAR_H = 10.0   # 사용자 요구: 기판 위 ~10 mm 높이에 이탈방지 밴드 배치
BAND_T = 2.0          # TPU 리텐션 밴드 두께
BAND_W = 8.0          # TPU 리텐션 밴드 폭
BAND_Y_POS = (24.0, -24.0)  # 상단(USB 아래) · 하단(안테나/여백) 2개 — 센서 핀 비간섭!

WALL_T = 2.4          # 외벽 두께 (TPU 95A 형태 유지 + 유연한 스냅인)
CASE_TOP_Z = PCB_Z1 + BAND_CLEAR_H + BAND_T  # 19.6 mm (외벽 상단 = 밴드 상단)

# 옆면 리튬이온 배터리 포켓 (803040 1000mAh 실측: 30.0 x 40.0 x 8.0 mm + PCM 포함 ~30.5 x 42.5 x 8.5 mm)
# 103040 (두께 10 mm)까지 여유롭게 수납, 리튬이온 파우치 압박 금지!
BAT_IN_W = 32.0       # X 방향 폭 (30.5 mm + 1.5 mm 여유)
BAT_IN_L = 45.0       # Y 방향 길이 (42.5 mm + 2.5 mm 전선 꺾임 여유)
BAT_IN_H = 11.5       # Z 방향 높이 (8.0~10.0 mm 셀 여유 수납)
BAT_WALL = 2.2        # 배터리 외벽 두께
BAT_Y_CENTER = 12.0   # 상단 쪽(JST-PH/스위치 근처)으로 정렬해 전선 최단 경로!

# 밑면 삼두 벨크로 걸이 고리 (표준 20~30 mm 폭 × 2.5~3.5 mm 두께 벨크로 팔찌 대응)
HOOK_N_X = (-26.0, 20.0)  # 고리 2개 X 중심 (메인+배터리 무게중심 대칭 & 100% 통짜 바닥 위!)
HOOK_W = 18.0             # 각 고리 폭 (X 방향: -35..-17, +11..+29)
STRAP_SLOT_Y = 32.0       # 벨크로 폭 수용 (20/25/30 mm 벨크로 모두 호환)
STRAP_GAP_Z = 4.2         # 벨크로 두께 수용 (겹친 벨크로 3.5 mm 여유 통과)
HOOK_T = 2.8              # 고리 암 두께 (TPU 인장/처짐 방지)
HOOK_NECK_Y = 6.0         # 고리 상단 뿌리 길이 (+Y 어깨쪽에서 매달림)
HOOK_LIP_Z = 1.6          # 고리 끝단 이탈방지 걸림턱 (팔을 흔들어도 안 빠짐!)

SEG = 48
OUT = Path(__file__).resolve().parent


# ═══════════════════════════════════════════════════════════════════════════
# 2. GEOMETRY HELPERS (Manifold3D CSG)
# ═══════════════════════════════════════════════════════════════════════════
def box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> mf.Manifold:
    return mf.Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def rbox(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, r: float) -> mf.Manifold:
    """Z축 모서리가 둥근 직육면체 (피부·배터리 파우치 보호)."""
    r = min(r, (x1 - x0) / 2 - 0.05, (y1 - y0) / 2 - 0.05)
    h = z1 - z0
    if r <= 0.05:
        return box(x0, x1, y0, y1, z0, z1)
    c1 = box(x0 + r, x1 - r, y0, y1, z0, z1)
    c2 = box(x0, x1, y0 + r, y1 - r, z0, z1)
    res = c1 + c2
    for cx in (x0 + r, x1 - r):
        for cy in (y0 + r, y1 - r):
            res += mf.Manifold.cylinder(h, r, r, SEG).translate([cx, cy, z0])
    return res


def build_case(hook_style: str = "hook_clip") -> Tuple[mf.Manifold, dict]:
    """
    hook_style:
      'hook_clip'   — 밑면 개방형 C-고리 2개 (팔찌 안 풀고 위에서 쓱 걸기 + 끝단 이탈방지 턱)
      'closed_loop' — 밑면 폐쇄형 루프 2개 (벨크로 통과시켜 초고정)
    """
    # --- 1) 메인 퍼프보드 외곽 쉘 ---
    mx0 = -POCKET_W / 2 - WALL_T
    mx1 = POCKET_W / 2 + WALL_T
    my0 = -POCKET_L / 2 - WALL_T
    my1 = POCKET_L / 2 + WALL_T
    main_shell = rbox(mx0, mx1, my0, my1, 0.0, CASE_TOP_Z, r=3.2)

    # --- 2) 좌측 일체형 배터리 포켓 외곽 쉘 (메인 좌벽과 공유해 컴팩트 & 견고!) ---
    # 공유 격벽 두께 = WALL_T (2.4 mm), 배터리 내부는 mx0 - BAT_IN_W ~ mx0
    bx1 = mx0 + WALL_T                     # 메인 좌벽에 완전히 겹쳐 접합
    bx0 = mx0 - BAT_IN_W - BAT_WALL        # 배터리 좌측 외벽
    by0 = BAT_Y_CENTER - BAT_IN_L / 2 - BAT_WALL
    by1 = BAT_Y_CENTER + BAT_IN_L / 2 + BAT_WALL
    bat_top_z = FLOOR_T + BAT_IN_H + 2.2   # 15.9 mm (배터리 수납 + 상단 보호 립)
    bat_shell = rbox(bx0, bx1, by0, by1, 0.0, bat_top_z, r=3.0)

    # 메인-배터리 연결부 부드러운 보강 리브 (하단 꺾임 피로 방지)
    gusset = box(mx0 - 4.0, mx0 + 1.0, by0 - 4.0, by1 + 4.0, 0.0, FLOOR_T + 3.0)

    body = main_shell + bat_shell + gusset

    # --- 3) 밑면 삼두 벨크로 걸이 고리 2개 (Z < 0 영역) ---
    # 팔뚝에 가로(X)로 감긴 벨크로 위쪽에 걸쳐서 중력으로 자연 안착 (개방구 = -Y 팔꿈치 방향)
    hook_y_top = STRAP_SLOT_Y / 2 + HOOK_NECK_Y     # +22.0 mm (어깨쪽 뿌리)
    hook_y_slot_top = STRAP_SLOT_Y / 2              # +16.0 mm (벨크로 상단 걸림면)
    hook_y_slot_bot = -STRAP_SLOT_Y / 2             # -16.0 mm (벨크로 하단)
    hook_z_bot = -(STRAP_GAP_Z + HOOK_T)            # -7.0 mm (고리 바닥)

    hooks = mf.Manifold()
    for hx in HOOK_N_X:
        hx0, hx1 = hx - HOOK_W / 2, hx + HOOK_W / 2
        # (a) 상단 뿌리 기둥 (+Y 쪽, 본체 바닥에 단단히 연결)
        neck = rbox(hx0, hx1, hook_y_slot_top, hook_y_top, hook_z_bot, 0.5, r=2.0)
        # (b) 피부/벨크로 쪽 걸이 암 (부드럽게 둥근 모서리)
        arm_y0 = hook_y_slot_bot - (HOOK_NECK_Y if hook_style == "closed_loop" else 3.5)
        arm = rbox(hx0, hx1, arm_y0, hook_y_top, hook_z_bot, -STRAP_GAP_Z, r=2.0)
        h_unit = neck + arm
        if hook_style == "closed_loop":
            # 하단도 닫아서 완전 폐쇄형 벨트 루프
            foot = rbox(hx0, hx1, hook_y_slot_bot - HOOK_NECK_Y, hook_y_slot_bot, hook_z_bot, 0.5, r=2.0)
            h_unit += foot
        else:
            # 개방형 C-고리 끝단 이탈방지 걸림턱 (+Z 방향으로 1.6 mm 올라옴, 벨크로가 쏙 걸림!)
            lip = rbox(hx0, hx1, arm_y0, arm_y0 + 3.8, -STRAP_GAP_Z - 0.5, -STRAP_GAP_Z + HOOK_LIP_Z, r=1.2)
            h_unit += lip
        hooks += h_unit

    body += hooks

    # --- 4) 내부 포켓 & 배선 컷아웃 빼내기 (Boolean Difference) ---
    cut = mf.Manifold()

    # 4-1. 메인 퍼프보드 수납 공간 (Z = PCB_Z0 ~ 위쪽 완전 개방)
    cut += rbox(-POCKET_W / 2, POCKET_W / 2, -POCKET_L / 2, POCKET_L / 2, PCB_Z0, CASE_TOP_Z + 2.0, r=1.2)

    # 4-2. 퍼프보드 밑 납땜 다리 여유 빈 공간 (둘레 3.2 mm 받침 레일은 그대로 유지!)
    cut += rbox(-POCKET_W / 2 + LEDGE_W, POCKET_W / 2 - LEDGE_W,
                -POCKET_L / 2 + LEDGE_W, POCKET_L / 2 - LEDGE_W,
                FLOOR_T, PCB_Z0 + 0.5, r=1.5)

    # 4-3. 바닥 방열·경량화 슬롯 (두 고리 사이 중앙 X=-9..+9에만 배치 → 고리 뿌리 100% 통짜 유지!)
    cut += rbox(-9.0, 9.0, -24.0, 24.0, -0.5, FLOOR_T + 0.5, r=3.0)

    # 4-4. 상단(+Y) Micro-USB 충전 & RST 버튼 & SW1 접근 컷아웃 (케이스 안 빼고 바로 USB 연결!)
    cut += box(-15.0, 18.0, POCKET_L / 2 - 1.0, my1 + 1.0, PCB_Z1 + 1.0, CASE_TOP_Z + 2.0)

    # 4-5. 우측(+X) 센서 배선(IMU · FSR×4 · EMG×2) 개방 창 (두 밴드 사이 넓은 구간 낮춤)
    cut += box(POCKET_W / 2 - 1.0, mx1 + 1.0,
               BAND_Y_POS[1] + BAND_W / 2 + 2.0, BAND_Y_POS[0] - BAND_W / 2 - 2.0,
               PCB_Z1 + 1.5, CASE_TOP_Z + 2.0)
    # 우측 하단 FSR 1(U행) 추가 배선 슬롯
    cut += box(POCKET_W / 2 - 1.0, mx1 + 1.0, -POCKET_L / 2 + 4.0, BAND_Y_POS[1] - BAND_W / 2 - 2.0,
               PCB_Z1 + 1.5, CASE_TOP_Z + 2.0)

    # 4-6. 좌측(-X) Board 2(LCD·모터) 확장용 8가닥 케이블 출구 슬롯 (배터리 아래 빈 공간 -Y 쪽)
    cut += box(mx0 - 1.0, -POCKET_W / 2 + 1.0, -POCKET_L / 2 + 5.0, by0 - 3.0,
               PCB_Z1 + 1.5, CASE_TOP_Z + 2.0)

    # 4-7. 배터리 내부 수납 포켓 (둥근 모서리 R=2.0 mm → Li-Po 파우치 손상 0!)
    bi_x0, bi_x1 = bx0 + BAT_WALL, mx0
    bi_y0, bi_y1 = by0 + BAT_WALL, by1 - BAT_WALL
    cut += rbox(bi_x0, bi_x1, bi_y0, bi_y1, FLOOR_T, bat_top_z + 2.0, r=2.0)

    # 4-8. 배터리 → 메인보드 내부 전선 통과 홈 (공유 격벽 상단 +Y 쪽, 선이 바깥으로 안 걸림!)
    cut += box(mx0 - 1.0, -POCKET_W / 2 + 1.0, bi_y1 - 10.0, bi_y1 - 1.0,
               PCB_Z1 + 0.5, bat_top_z + 2.0)

    # 4-9. 배터리 엄지 밀어내기 슬롯 (좌측 고리 -35..-17과 완전 분리: X=-58..-40)
    cut += rbox(bi_x0 + 6.0, min(bi_x1 - 7.0, -40.0), bi_y0 + 10.0, bi_y1 - 10.0, -0.5, FLOOR_T + 0.5, r=3.5)

    shell = body - cut

    # --- 5) TPU 이탈방지 리텐션 밴드 2개 (메인보드 위 Z = PCB_Z1 + 10 mm) ---
    # 좌우 외벽(mx0..mx1)을 잇는 탄성 브리지 → TPU 95A 유연성으로 한쪽씩 보드 밀어 넣어 고정!
    bz0 = PCB_Z1 + BAND_CLEAR_H
    bz1 = bz0 + BAND_T
    for by in BAND_Y_POS:
        band = box(mx0 + 0.4, mx1 - 0.4, by - BAND_W / 2, by + BAND_W / 2, bz0, bz1)
        # 밴드 양끝 외벽 연결부 보강 (찢어짐 방지)
        for ex in (mx0, mx1 - WALL_T - 1.2):
            band += box(ex, ex + WALL_T + 1.2, by - BAND_W / 2 - 1.0, by + BAND_W / 2 + 1.0, bz0 - 2.0, bz1)
        shell += band

    # --- 6) 배터리 상단 이탈방지 TPU 리텐션 밴드 1개 (배터리 포켓 중앙 가로지름) ---
    bat_band = box(bx0 + 0.4, mx0 + WALL_T - 0.4,
                   BAT_Y_CENTER - 4.5, BAT_Y_CENTER + 4.5,
                   bat_top_z - 2.0, bat_top_z)
    shell += bat_band

    # 바닥 기준을 Z=0으로 올려서 슬라이서에 불러올 때 바로 베드에 안착되게 정규화!
    shell = shell.translate([0.0, 0.0, -hook_z_bot])

    info = {
        "style": hook_style,
        "overall_x_mm": round(mx1 - bx0, 1),
        "overall_y_mm": round(my1 - my0, 1),
        "overall_z_mm": round(CASE_TOP_Z - hook_z_bot, 1),
        "pcb_pocket_mm": (POCKET_W, POCKET_L),
        "bat_pocket_mm": (BAT_IN_W, BAT_IN_L, BAT_IN_H),
        "band_clear_above_pcb_mm": BAND_CLEAR_H,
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


def render_preview(meshes: dict, info_map: dict, out_png: Path) -> None:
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
    inf = info_map["hook_clip"]

    # Bounds for consistent aspect
    xmin, xmax = v_h[:, 0].min() - 4, v_h[:, 0].max() + 4
    ymin, ymax = v_h[:, 1].min() - 4, v_h[:, 1].max() + 4
    zmin, zmax = -2, v_h[:, 2].max() + 4

    views = [
        ((32, -55),  "① 등각 상면 (TPU 밴드 2개 + 배터리 포켓 + USB/센서 컷아웃)", v_h, f_h, "#5eead4", "#0f766e"),
        ((-32, 130), "② 등각 밑면 (삼두 벨크로 C-고리 2개 + 이탈방지 턱)",           v_h, f_h, "#93c5fd", "#1d4ed8"),
        ((90, -90),  "③ 정면 위에서 (좌: 803040 배터리 / 우: 6×8cm 퍼프보드)",       v_h, f_h, "#5eead4", "#0f766e"),
        ((-90, -90), "④ 정면 아래에서 (삼두 접촉면 · 고리 2개 무게중심 배치)",       v_h, f_h, "#93c5fd", "#1d4ed8"),
        ((6, 0),     "⑤ 측면도 (밑면 C-고리 걸림턱 · 3.8mm 납땜유격 · 10mm 밴드)",   v_h, f_h, "#fde68a", "#b45309"),
        ((-30, 128), "⑥ 보너스: 폐쇄형 벨트 루프 버전 (closed_loop.stl)",           v_l, f_l, "#c4b5fd", "#5b21b6"),
    ]

    for idx, (el_az, title, vv, ff, fc, ec) in enumerate(views, 1):
        ax = fig.add_subplot(2, 3, idx, projection="3d")
        ax.set_facecolor("#ffffff")
        poly = Poly3DCollection(vv[ff], facecolor=fc, edgecolor=ec, linewidths=0.08, alpha=0.96)
        ax.add_collection3d(poly)
        ax.set_xlim(xmin, xmax)
        ax.set_ylim(ymin, ymax)
        ax.set_zlim(zmin, zmax)
        ax.set_box_aspect((xmax - xmin, ymax - ymin, (zmax - zmin) * 1.15))
        ax.view_init(*el_az)
        ax.set_title(title, fontsize=10.5, fontweight="bold", pad=6)
        ax.set_axis_off()

    fig.suptitle(
        f"Synchronizing Hands — 삼두 벨크로 걸이형 TPU 메인보드+배터리 케이스\n"
        f"전체 {inf['overall_x_mm']}×{inf['overall_y_mm']}×{inf['overall_z_mm']} mm  |  "
        f"퍼프보드 포켓 {inf['pcb_pocket_mm'][0]}×{inf['pcb_pocket_mm'][1]} mm (납땜유격 {inf['solder_clearance_mm']}mm · 밴드높이 {inf['band_clear_above_pcb_mm']}mm)  |  "
        f"배터리 포켓 {inf['bat_pocket_mm'][0]}×{inf['bat_pocket_mm'][1]}×{inf['bat_pocket_mm'][2]} mm  |  "
        f"벨크로 고리 폭 {inf['strap_slot_mm'][0]}×{inf['strap_slot_mm'][1]} mm",
        fontsize=12, fontweight="bold", y=0.98
    )
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(out_png)
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    meshes, infos = {}, {}
    for style in ("hook_clip", "closed_loop"):
        m, info = build_case(style)
        assert m.status() == mf.Error.NoError, f"Non-manifold mesh in {style}: {m.status()}"
        stl_path = OUT / f"triceps_case_{style}.stl"
        v, f = save_stl(m, stl_path, f"triceps_case_{style}")
        meshes[style] = (v, f)
        infos[style] = info
        print(f"[{style}] OK ({m.status()}) | {info['overall_x_mm']}x{info['overall_y_mm']}x{info['overall_z_mm']} mm | "
              f"vol={info['volume_cm3']} cm3 | tris={len(f)} -> {stl_path.name}")

    preview_path = OUT / "triceps_case_preview.png"
    render_preview(meshes, infos, preview_path)
    print("PREVIEW SAVED:", preview_path)


if __name__ == "__main__":
    main()
