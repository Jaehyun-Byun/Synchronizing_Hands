"""TPU 팔뚝 밴드 v3: 펼친 띠를 감아서 벨크로로 잠그는 방식.
EMG 모듈 2개 + IMU 1개 + FSR(근압력) 4개.

실행 (프로젝트 폴더에서):
    uv run --no-project --with manifold3d --with numpy --with matplotlib python hardware/emg_band/make_emg_band.py

결과 (hardware/emg_band/):
    emg_band_S.stl  팔뚝 둘레 17.5~20.5 cm
    emg_band_M.stl  팔뚝 둘레 20.0~23.0 cm
    emg_band_L.stl  팔뚝 둘레 22.5~25.5 cm
    fsr_pucks.stl   FSR 402 위에 붙이는 누름판 4개 (지름 11, 두께 1.2) (힘을 FSR 가운데로 모음)
    emg_band_preview.png

출력: TPU 95A, 납작하게 (모듈 자리가 위). 서포트 없음. 띠가 길어서 출력판에 대각선으로 놓음.

좌표 (펼친 상태): X = 띠 길이 (감으면 팔 둘레), Y = 띠 폭 (+Y = 팔꿈치 쪽), Z = 두께 (0 = 피부 쪽).
벨크로: X=0 쪽 끝 바깥면에 루프(보들보들한 쪽), 반대쪽 끝 피부 쪽 면에 후크(까끌한 쪽)를 붙임.
감아서 후크 쪽 끝을 바깥에서 덮어 누름. 겹치는 길이 45~15 mm 사이에서 마음대로 조임.

팔 위치 (오른팔, 손바닥 = 0°, 엄지 쪽 = 90°):
    0° 손바닥  EMG1 (굽힘근)     45° FSR1     90° 엄지 쪽  IMU     135° FSR2
    180° 손등  EMG2 (폄근)       225° FSR3    270° 새끼 쪽 = 벨크로(겹치는 곳)   315° FSR4
FSR은 EMG, IMU 사이 45° 자리. 벨크로 겹침은 새끼 쪽. 가장 조이면 FSR4 바깥면까지 덮지만, FSR은 피부 쪽이라 상관없음.
EMG, IMU 자리와는 안 겹침 (스크립트가 확인).

# 실측 = 사용자가 잰 값, # 추정 = 사진 비례로 추정한 값
"""
from pathlib import Path

import manifold3d as mf
import numpy as np

# ---------- 띠 ----------
SIZES = {"S": 175.0, "M": 200.0, "L": 225.0}   # 가장 조였을 때 안쪽 둘레 (mm)
BAND_W = 50.0         # 띠 폭 (팔 길이 방향)
STRAP_T = 2.0         # 띠 두께 (얇을수록 잘 감김)
CORNER_R = 6.0
VELCRO_LEN = 42.0     # 벨크로 붙이는 길이 (양쪽 끝 각각). 가장 조이면 전부 겹침
VELCRO_MIN = 12.0     # 이보다 덜 겹치면 잘 안 붙음 -> 조절 범위 = 42 - 12 = 30 mm

# ---------- EMG 모듈 (SICHIRAY) ----------
# 기판은 밴드 안쪽(피부 쪽)의 널널한 사각 홈에 꽂고 양면테이프로 고정. 전극이 피부 쪽, 잭 면이 밴드 쪽.
# 홈 깊이를 기판보다 깊게 하려고 그 자리만 바깥쪽으로 두껍게(받침) 함.
# 잭은 밴드를 뚫은 구멍으로 바깥에 나오고, 구멍이 팔꿈치 쪽 끝까지 트여 있어 플러그를 꽂음.
PCB_W = 22.5          # 띠 길이 방향 (기판 짧은 변)        # 사진 2장+줄자
PCB_L = 33.5          # 띠 폭(팔 길이) 방향 (긴 변)       # 사진 2장+줄자
PCB_T = 1.6
ELEC_W = 13.5         # 전극 긴 변 (띠 길이 방향)         # 사진+줄자
ELEC_L = 6.3          # 전극 짧은 변 (팔 길이 방향)       # 사진+줄자
ELEC_PITCH = 11.7     # 전극 가운데끼리 간격 (사이 틈 약 5.4)  # 사진+줄자
EMG_CLR = 0.8         # 사각 홈 여유 (한쪽). 널널하게
EMG_POCKET = 2.0      # 홈 깊이. 기판(1.6)이 다 들어가고 전극만 피부 쪽으로 1.6 mm 나옴
EMG_ROOF = 1.2        # 홈 위 덮개 두께 -> 그 자리 밴드 두께 3.2 mm
ELEC_H = 2.0          # 전극이 기판에서 나온 높이         # 사진
JACK_W = 5.0          # 잭 폭                              # 실측
JACK_L = 15.0         # 잭 길이 (기판 끝에서 안쪽으로)     # 실측
JACK_H = 4.6          # 잭 높이 (기판 윗면에서)            # 사진+줄자
JACK_HOLE_W = 6.0     # 잭 구멍 폭 (잭 5 + 한쪽 0.5)
JACK_HOLE_CLR = 0.5   # 잭 구멍 길이 여유

# ---------- IMU (MPU-6050 GY-521) ----------
IMU_W = 21.2          # 띠 길이 방향 (핀 줄이 이 변에)
IMU_L = 16.4          # 띠 폭 방향
IMU_T = 1.6
IMU_FLOOR = 1.2
IMU_PIN_STRIP = 3.5

# ---------- FSR 402 ----------
FSR_D = 15.8          # 동그란 부분 지름 ("1.5cm 보다 살짝 큼")   # 실측
FSR_TAIL_W = 7.5      # 꼬리 홈 폭 (넉넉히)                       # 추정
PUCK_D = 11.0         # 누름판 지름 (감지부 안쪽)
RING_OUT = FSR_D + 2 * 0.4 + 4.6   # 바깥면 고리 표시 바깥 지름
RING_IN = RING_OUT - 1.6
FSR_POCKET = 1.0      # 피부 쪽 홈 깊이. FSR(0.3) + 누름판(1.2) = 1.5 라서 누름판이 0.5 튀어나와 근육을 누름
FSR_TAIL_DEPTH = 0.5  # 꼬리 홈 깊이
MARK_DEPTH = 0.5      # 바깥면 표시 깊이 (고리 + 번호 점)

# ---------- 끼움 ----------
CLR = 0.4
LIP = 1.0
LIP_T = 1.2
BOSS_MARGIN = 2.5

OUT = Path(__file__).resolve().parent
YC = BAND_W / 2


def box(x0, x1, y0, y1, z0, z1):
    return mf.Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def cyl(x, y, z0, z1, d, d2=None, seg=48):
    r2 = (d2 if d2 is not None else d) / 2
    return mf.Manifold.cylinder(z1 - z0, d / 2, r2, seg).translate([x, y, z0])


def rounded_strip(x0, x1, z0, z1):
    r = CORNER_R
    pts = []
    for cx, cy in ((x0 + r, r), (x1 - r, r), (x1 - r, BAND_W - r), (x0 + r, BAND_W - r)):
        pts.append(cyl(cx, cy, z0, z1, 2 * r))
    return mf.Manifold.batch_hull(pts)


def layout(c_min):
    """띠 위 X 위치. 가장 조인 둘레(c_min)에서 각도가 맞도록 배치."""
    cn = c_min + np.pi * STRAP_T          # 감았을 때 띠 가운데 선 길이
    fsr_half = FSR_D / 2 + CLR
    u_a = 5 * cn / 8 + fsr_half + 1.0     # 띠 시작 = FSR3 바로 뒤 (새끼 쪽으로)
    def d(u):
        return (u - u_a) % cn
    pos = {
        "FSR4 (315°)": d(7 * cn / 8), "EMG1 손바닥": d(0.0), "FSR1 (45°)": d(cn / 8),
        "IMU 엄지 쪽": d(cn / 4), "FSR2 (135°)": d(3 * cn / 8), "EMG2 손등": d(cn / 2),
        "FSR3 (225°)": d(5 * cn / 8),
    }
    end = cn + VELCRO_LEN
    return cn, pos, end


def emg_parts(x0):
    """피부 쪽 널널한 사각 홈 + 잭 크기만 한 구멍.
    홈을 팔꿈치 쪽 끝에 붙여서 그쪽이 트여 있음 -> 잭 입구가 밴드 끝에 와서 플러그가 바로 꽂힘."""
    hw, hl = PCB_W / 2 + EMG_CLR, PCB_L / 2 + EMG_CLR
    yc = emg_yc()
    top = EMG_POCKET + EMG_ROOF
    boss = box(x0 - hw - BOSS_MARGIN, x0 + hw + BOSS_MARGIN, yc - hl - BOSS_MARGIN, BAND_W, 0, top)
    cut = box(x0 - hw, x0 + hw, yc - hl, BAND_W + 1, -1, EMG_POCKET)
    jy1 = BAND_W                      # 기판을 팔꿈치 쪽 끝까지 밀어 넣으면 잭 끝 = 밴드 끝
    jy0 = jy1 - EMG_CLR - JACK_L - JACK_HOLE_CLR
    cut += box(x0 - JACK_HOLE_W / 2, x0 + JACK_HOLE_W / 2, jy0, jy1 + 1, -1, top + 1)
    return boss, cut, None


def emg_yc():
    """EMG 홈 가운데 (팔 길이 방향). 홈 끝이 밴드 팔꿈치 쪽 끝과 맞음."""
    return BAND_W - (PCB_L / 2 + EMG_CLR)


def imu_parts(x0):
    hw, hl = IMU_W / 2 + CLR, IMU_L / 2 + CLR
    top = IMU_FLOOR + IMU_T
    boss = box(x0 - hw - BOSS_MARGIN, x0 + hw + BOSS_MARGIN, YC - hl - BOSS_MARGIN,
               YC + hl + BOSS_MARGIN, 0, top + LIP_T)
    cut = box(x0 - hw, x0 + hw, YC - hl, YC + hl, IMU_FLOOR, top + 0.05)
    cut += box(x0 - hw + LIP, x0 + hw - LIP, YC - hl + LIP, YC + hl + BOSS_MARGIN + 1, top, top + 20)
    cut += box(x0 - hw, x0 + hw, YC + hl - IMU_PIN_STRIP, YC + hl, IMU_FLOOR - 0.8, IMU_FLOOR + 0.05)
    return boss, cut, None   # 구멍 기둥 없음 (오히려 안 들어가서 뺌)


def fsr_parts(x0, num):
    """피부 쪽 면에 FSR 붙일 자리 원 표시만 (얇은 선, 깊이 0.4). 홈은 안 팜."""
    d = FSR_D + 2 * CLR
    cut = cyl(x0, YC, -1, 0.4, d + 1.6, seg=64) - cyl(x0, YC, -2, 1, d, seg=64)
    return None, cut, None


def fsr_mark(x0, num):
    """바깥면 표시: FSR 바로 위 고리 + 손목 쪽에 번호만큼 점 (FSR1 = 점 1개).
    모듈 받침보다 먼저 깎아서, 받침과 겹치는 곳은 받침이 덮음."""
    zt = STRAP_T - MARK_DEPTH
    m = cyl(x0, YC, zt, STRAP_T + 1, RING_OUT, seg=64) - cyl(x0, YC, zt - 1, STRAP_T + 2, RING_IN, seg=64)
    for k in range(num):
        m += cyl(x0 + (k - (num - 1) / 2) * 3.2, YC - RING_OUT / 2 - 2.5, zt, STRAP_T + 1, 1.8, seg=20)
    return m


def build(c_min):
    cn, pos, end = layout(c_min)
    band = rounded_strip(0, end, 0, STRAP_T)
    for name, x in pos.items():
        if name.startswith("FSR"):
            band -= fsr_mark(x, int(name[3]))
    cuts, adds = [], []
    for name, x in pos.items():
        part = emg_parts if name.startswith("EMG") else imu_parts if name.startswith("IMU") else fsr_parts
        boss, cut, extra = part(x, int(name[3])) if name.startswith("FSR") else part(x)
        if boss is not None:
            band += boss
        cuts.append(cut)
        if extra is not None:
            adds.append(extra)
    for c in cuts:
        band -= c
    for a in adds:
        band += a
    return band, dict(cn=cn, pos=pos, end=end)


def check(info):
    """모듈끼리 간격, 벨크로 겹침이 EMG, IMU 와 안 부딪히는지."""
    pos, cn = info["pos"], info["cn"]
    overlap_end = VELCRO_LEN     # 가장 조였을 때 바깥 띠가 덮는 끝
    # FSR 홈(피부 쪽)은 모듈 받침(바깥쪽)과 층이 달라서, 모듈 홈 크기끼리만 비교
    half = {"EMG": PCB_W / 2 + EMG_CLR + 0.5, "IMU": IMU_W / 2 + CLR, "FSR": FSR_D / 2 + CLR}
    boss = {"EMG": PCB_W / 2 + EMG_CLR + BOSS_MARGIN, "IMU": IMU_W / 2 + CLR + BOSS_MARGIN}
    items = sorted((x, n) for n, x in pos.items())
    problems = []
    for (x1, n1), (x2, n2) in zip(items, items[1:]):
        gap = (x2 - half[n2[:3]]) - (x1 + half[n1[:3]])
        if gap < 1.0:
            problems.append(f"{n1} 와 {n2} 간격 {gap:.1f} mm")
    for x, n in items:
        if not n.startswith("FSR") and x - boss[n[:3]] < overlap_end + 1:
            problems.append(f"{n} 가 벨크로 겹침({overlap_end:.0f} mm)에 걸림")
    last = items[-1]
    if last[0] + half[last[1][:3]] > cn - 0.5:
        problems.append(f"{last[1]} 가 후크 벨크로 자리에 걸림")
    return problems, overlap_end


def save_stl(m, path, name=b"band"):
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
        fh.write(name.ljust(80, b" "))
        fh.write(np.uint32(len(f)).tobytes())
        fh.write(rec.tobytes())
    return v, f


def preview(info, path):
    """실제 치수 그대로 그린 위, 아래 도면 (M 사이즈)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, FancyBboxPatch, Rectangle
    plt.rcParams["font.family"] = "Malgun Gothic"
    plt.rcParams["axes.unicode_minus"] = False
    end, pos, cn = info["end"], info["pos"], info["cn"]
    fig, axes = plt.subplots(2, 1, figsize=(16, 7.5), dpi=110)
    for ax, side in zip(axes, ("top", "bottom")):
        ax.add_patch(FancyBboxPatch((0, 0), end, BAND_W, boxstyle=f"round,pad=0,rounding_size={CORNER_R}",
                                    fc="#E1F5EE", ec="#0F6E56", lw=1))
        if side == "top":
            loop = min(pos.values()) - RING_OUT / 2 - 1   # FSR4 고리 앞까지만
            ax.add_patch(Rectangle((0, 2), loop, BAND_W - 4, fc="#FAEEDA", ec="#BA7517", lw=1, ls="--", alpha=0.6))
            ax.text(loop / 2, BAND_W + 3, f"루프 벨크로 (바깥면, {loop:.0f} mm)", ha="center", fontsize=9, color="#854F0B")
        else:
            ax.add_patch(Rectangle((cn, 2), VELCRO_LEN, BAND_W - 4, fc="#FAEEDA", ec="#BA7517", lw=1, ls="--"))
            ax.text(cn + VELCRO_LEN / 2, BAND_W + 3, "후크 벨크로 (피부 쪽 면)", ha="center", fontsize=9, color="#854F0B")
        for name, x in pos.items():
            if name.startswith("EMG"):
                hw, hl = PCB_W / 2 + EMG_CLR, PCB_L / 2 + EMG_CLR
                yc = emg_yc()
                jy0 = BAND_W - EMG_CLR - JACK_L - JACK_HOLE_CLR
                pcb_y0 = BAND_W - EMG_CLR - PCB_L
                if side == "bottom":
                    ax.add_patch(Rectangle((x - hw, yc - hl), 2 * hw, BAND_W - yc + hl, fc="#C0DD97", ec="#0F6E56"))
                    ax.add_patch(Rectangle((x - PCB_W / 2, pcb_y0), PCB_W, PCB_L, fc="none", ec="#3B6D11", ls=":"))
                    for i in (-1, 0, 1):
                        ey = pcb_y0 + PCB_L / 2 + i * ELEC_PITCH
                        ax.add_patch(Rectangle((x - ELEC_W / 2, ey - ELEC_L / 2), ELEC_W, ELEC_L, fc="#FAC775", ec="#854F0B"))
                else:
                    bw = hw + BOSS_MARGIN
                    ax.add_patch(Rectangle((x - bw, yc - hl - BOSS_MARGIN), 2 * bw, BAND_W - yc + hl + BOSS_MARGIN,
                                           fc="#9FE1CB", ec="#0F6E56"))
                    ax.add_patch(Rectangle((x - hw, yc - hl), 2 * hw, BAND_W - yc + hl, fc="none", ec="#0F6E56", ls=":"))
                ax.add_patch(Rectangle((x - JACK_HOLE_W / 2, jy0), JACK_HOLE_W, BAND_W - jy0, fc="white", ec="#2C2C2A"))
                ax.add_patch(Rectangle((x - JACK_W / 2, BAND_W - EMG_CLR - JACK_L), JACK_W, JACK_L, fc="#2C2C2A", ec="none"))
                if side == "top":
                    ax.text(x, jy0 - 1, "잭 구멍", ha="center", va="top", fontsize=8)
            elif name.startswith("IMU"):
                bw, bl = IMU_W / 2 + CLR + BOSS_MARGIN, IMU_L / 2 + CLR + BOSS_MARGIN
                ax.add_patch(Rectangle((x - bw, YC - bl), 2 * bw, 2 * bl, fc="#9FE1CB", ec="#0F6E56"))
                if side == "top":
                    ax.add_patch(Rectangle((x - IMU_W / 2, YC - IMU_L / 2), IMU_W, IMU_L, fc="white", ec="#0F6E56"))
            else:
                ax.add_patch(Circle((x, YC), FSR_D / 2 + CLR + 0.4, fc="none", ec="#A32D2D",
                                    lw=2 if side == "bottom" else 1, ls="-" if side == "bottom" else ":"))
                if side == "top":
                    ax.add_patch(Circle((x, YC), (RING_OUT + RING_IN) / 4, fc="none", ec="#A32D2D", lw=2.5))
                    num = int(name[3])
                    for k in range(num):
                        ax.add_patch(Circle((x + (k - (num - 1) / 2) * 3.2, YC - RING_OUT / 2 - 2.5), 0.9, fc="#A32D2D", ec="none"))
            ax.text(x, -5, f"{name}\n{x:.0f} mm", ha="center", va="top", fontsize=9)
        ax.text(end + 3, BAND_W - 2, "팔꿈치 쪽", fontsize=9, va="top")
        ax.text(end + 3, 2, "손목 쪽", fontsize=9)
        ax.set_title("위에서 본 바깥면 (모듈 끼우는 쪽)" if side == "top" else
                     "피부 쪽 면 (위 그림을 위아래로 뒤집지 않고 비춰 본 모습): EMG 사각 홈 (깊이 2 mm, 팔꿈치 쪽 트임), FSR 원 표시", fontsize=11)
        ax.set_xlim(-8, end + 25); ax.set_ylim(-16, BAND_W + 8)
        ax.set_aspect("equal"); ax.axis("off")
    fig.tight_layout()
    fig.savefig(path)


if __name__ == "__main__":
    for size, c_min in SIZES.items():
        band, info = build(c_min)
        problems, ov = check(info)
        v, f = save_stl(band, OUT / f"emg_band_{size}.stl", b"emg_band")
        rng = f"{c_min / 10:.1f}~{(c_min + VELCRO_LEN - VELCRO_MIN) / 10:.1f} cm"
        print(f"[{size}] 둘레 {rng}, 띠 길이 {info['end']:.0f} mm, 상태 {band.status()}, "
              f"겹침 {ov:.0f} mm, 문제 {problems or '없음'}")
        if size == "M":
            preview(info, OUT / "emg_band_preview.png")
            for n, x in info["pos"].items():
                print(f"    {n}: 띠 시작에서 {x:.1f} mm")
    pucks = None
    for k in range(4):
        p = cyl(k * (PUCK_D + 4), 0, 0, 1.2, PUCK_D, seg=64)
        pucks = p if pucks is None else pucks + p
    save_stl(pucks, OUT / "fsr_pucks.stl", b"fsr_pucks")
    print("저장:", OUT)
