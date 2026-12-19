"""Intuitive, zero-detour Top-Right Battery + 3-Pin Switch wiring diagram (Front + Back Mirrored)."""

from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent / "out"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def build_panel(ox: float, oy: float, mirrored: bool, title: str, subtitle: str) -> str:
    cols = list(range(12, 23))  # 12..22
    rows = ["A", "B", "C", "D", "E", "F", "G"]
    cell = 50.0
    pad_m = 34.0
    bw = (len(cols) - 1) * cell + 2 * pad_m
    bh = (len(rows) - 1) * cell + 2 * pad_m

    def xy(row: str, col: int):
        ri = rows.index(row)
        ci = (len(cols) - 1 - (col - 12)) if mirrored else (col - 12)
        return ox + pad_m + ci * cell, oy + pad_m + ri * cell

    g: list[str] = []
    # Panel titles (placed high above battery pouch!)
    g.append(f'<text x="{ox}" y="{oy - 146}" font-size="18" font-weight="900" fill="#0f172a">{title}</text>')
    g.append(f'<text x="{ox}" y="{oy - 124}" font-size="12" font-weight="700" fill="#475569">{subtitle}</text>')

    # Perfboard substrate
    bg_col = "#dfc596" if mirrored else "#e6cfa4"
    g.append(
        f'<rect x="{ox:.1f}" y="{oy:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="14" '
        f'fill="{bg_col}" stroke="#b89862" stroke-width="2.2"/>'
    )

    # Col 21 yellow insulation moat (C..G)
    x21, _ = xy("A", 21)
    _, yc = xy("C", 21)
    _, yg = xy("G", 21)
    g.append(f'<rect x="{x21-17:.1f}" y="{yc-16:.1f}" width="34" height="{yg-yc+32:.1f}" rx="8" fill="#fef08a" fill-opacity="0.45"/>')

    # Column & row coords
    for c in cols:
        cx, _ = xy("A", c)
        g.append(f'<text x="{cx:.1f}" y="{oy + 14:.1f}" font-size="11.5" font-weight="800" fill="#334155" text-anchor="middle">{c}</text>')
        g.append(f'<text x="{cx:.1f}" y="{oy + bh - 6:.1f}" font-size="11.5" font-weight="800" fill="#334155" text-anchor="middle">{c}</text>')
    for r in rows:
        _, ry = xy(r, 12)
        g.append(f'<text x="{ox + 13:.1f}" y="{ry + 4:.1f}" font-size="12" font-weight="800" fill="#334155" text-anchor="middle">{r}</text>')
        g.append(f'<text x="{ox + bw - 13:.1f}" y="{ry + 4:.1f}" font-size="12" font-weight="800" fill="#334155" text-anchor="middle">{r}</text>')

    # Pads
    for r in rows:
        for c in cols:
            px, py = xy(r, c)
            g.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="10" fill="#c9a56b" stroke="#9e7b43" stroke-width="1.1"/>')
            g.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.2" fill="#6b4f27"/>')

    # Existing Stage 1 Power Lines (C22 +3.3V RED, E20 -GND BLACK)
    x22, y_c22 = xy("C", 22)
    _, y_g22 = xy("G", 22)
    x20, y_e20 = xy("E", 20)
    _, y_g20 = xy("G", 20)
    x16, _ = xy("E", 16)
    x12, _ = xy("C", 12)

    g.append(f'<polyline points="{x12:.1f},{y_c22:.1f} {x22:.1f},{y_c22:.1f} {x22:.1f},{y_g22:.1f}" fill="none" stroke="#dc2626" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round" opacity="0.72"/>')
    g.append(f'<polyline points="{x16:.1f},{y_e20:.1f} {x20:.1f},{y_e20:.1f} {x20:.1f},{y_g20:.1f}" fill="none" stroke="#1e293b" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round" opacity="0.72"/>')
    g.append(f'<circle cx="{x22:.1f}" cy="{y_c22:.1f}" r="8" fill="#dc2626"/><text x="{x22:.1f}" y="{y_c22+3.5:.1f}" font-size="11" font-weight="900" fill="#fff" text-anchor="middle">+</text>')
    g.append(f'<circle cx="{x20:.1f}" cy="{y_e20:.1f}" r="8" fill="#1e293b"/><text x="{x20:.1f}" y="{y_e20+3.5:.1f}" font-size="11" font-weight="900" fill="#fff" text-anchor="middle">−</text>')

    # LoLin32 Lite Body (Cols 12..16, Rows B..G)
    x_e12, y_b = xy("B", 12)
    x_e16, y_g = xy("G", 16)
    ex0 = min(x_e12, x_e16) - 22
    ex1 = max(x_e12, x_e16) + 20
    ey0 = y_b - 18
    ey1 = y_g + 22
    op_e = "0.22" if mirrored else "0.94"
    g.append(
        f'<rect x="{ex0:.1f}" y="{ey0:.1f}" width="{ex1 - ex0:.1f}" height="{ey1 - ey0:.1f}" rx="10" '
        f'fill="#111827" fill-opacity="{op_e}" stroke="#030712" stroke-width="2" '
        f'{"stroke-dasharray=\"6,4\"" if mirrored else ""}/>'
    )

    # White JST-PH Connector at Top-Right of LoLin32
    x_c15, _ = xy("C", 15)
    x_c16, _ = xy("C", 16)
    jst_cx = (x_c15 + x_c16) / 2
    jst_w, jst_h = 74.0, 48.0
    jx0, jy0 = jst_cx - jst_w / 2, y_b - 10
    g.append(f'<rect x="{jx0-5:.1f}" y="{jy0-5:.1f}" width="{jst_w+10:.1f}" height="{jst_h+10:.1f}" rx="9" fill="#39ff14" fill-opacity="0.32" stroke="#00c853" stroke-width="2.6"/>')
    g.append(f'<rect x="{jx0:.1f}" y="{jy0:.1f}" width="{jst_w:.1f}" height="{jst_h:.1f}" rx="5" fill="#ffffff" fill-opacity="{"0.82" if mirrored else "0.98"}" stroke="#0f172a" stroke-width="2"/>')

    jp_plus_x = (jx0 + 18) if mirrored else (jx0 + jst_w - 18)
    jp_minus_x = (jx0 + jst_w - 18) if mirrored else (jx0 + 18)
    jp_leg_y = jy0 + 34

    # LoLin32 right pins E16(G), F16(12), G16(14)
    for r, lbl in [("E", "G"), ("F", "12"), ("G", "14")]:
        px, py = xy(r, 16)
        g.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="7.5" fill="#f8fafc" stroke="#1e293b" stroke-width="1.6"/>')
        g.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="#d97706"/>')
        tx = px + 14 if mirrored else px - 14
        anc = "start" if mirrored else "end"
        g.append(f'<text x="{tx:.1f}" y="{py+4:.1f}" font-size="11.5" font-weight="800" fill="{"#1e293b" if mirrored else "#f8fafc"}" text-anchor="{anc}">{lbl}</text>')

    mid_esp = (ex0 + ex1) / 2
    g.append(f'<text x="{mid_esp:.1f}" y="{y_e20+22:.1f}" font-size="14" font-weight="900" fill="{"#334155" if mirrored else "#f8fafc"}" text-anchor="middle">LoLin32 본체</text>')
    g.append(f'<text x="{mid_esp:.1f}" y="{y_e20+40:.1f}" font-size="10.5" font-weight="700" fill="{"#b91c1c" if mirrored else "#fbbf24"}" text-anchor="middle">{"(뒤집힌 뒷면 · 투시)" if mirrored else "(B~D행 덮고 있음)"}</text>')

    # ═══════════════════════════════════════════════════════════════════════
    # ACTUAL SILVER 3.7V LI-PO BATTERY POUCH ABOVE THE BOARD!
    # ═══════════════════════════════════════════════════════════════════════
    x_a20, y_a = xy("A", 20)
    x_a21, _ = xy("A", 21)
    x_a22, _ = xy("A", 22)

    bat_w, bat_h = abs(x_a21 - jp_minus_x) + 44.0, 68.0
    bat_cx = (jp_minus_x + x_a21) / 2
    bat_x0 = bat_cx - bat_w / 2
    bat_y0 = oy - 114.0
    bat_y1 = bat_y0 + bat_h

    # Silver pouch with yellow Kapton tape strip at bottom
    g.append(f'<rect x="{bat_x0:.1f}" y="{bat_y0:.1f}" width="{bat_w:.1f}" height="{bat_h:.1f}" rx="9" fill="#e2e8f0" stroke="#64748b" stroke-width="2.2"/>')
    g.append(f'<rect x="{bat_x0+4:.1f}" y="{bat_y1-13:.1f}" width="{bat_w-8:.1f}" height="10" rx="3" fill="#facc15" stroke="#ca8a04" stroke-width="1"/>')
    g.append(f'<text x="{bat_cx:.1f}" y="{bat_y0+26:.1f}" font-size="13.5" font-weight="900" fill="#0f172a" text-anchor="middle">3.7V 리튬이온 배터리</text>')
    g.append(f'<text x="{bat_cx:.1f}" y="{bat_y0+44:.1f}" font-size="10.5" font-weight="700" fill="#475569" text-anchor="middle">은색 파우치 (3선: 빨강 · 노랑 · 검정)</text>')

    # 3 wire exit points from bottom of battery pouch (aligned directly toward their destinations!)
    w_blk_x = jp_minus_x
    w_ntc_x = (jp_minus_x + x_a21) / 2
    w_red_x = x_a21

    # 1) BLACK WIRE (-) STRAIGHT DOWN from Battery -> LoLin32 JST-PH (-) leg! (ZERO DETOUR!)
    g.append(f'<polyline points="{w_blk_x:.1f},{bat_y1:.1f} {w_blk_x:.1f},{jp_leg_y-9:.1f}" fill="none" stroke="#39ff14" stroke-width="9" stroke-linecap="round" opacity="0.50"/>')
    g.append(f'<polyline points="{w_blk_x:.1f},{bat_y1:.1f} {w_blk_x:.1f},{jp_leg_y-9:.1f}" fill="none" stroke="#1e293b" stroke-width="4.2" stroke-linecap="round"/>')
    blk_lbl_x = w_blk_x + (48 if mirrored else -48)
    g.append(f'<text x="{blk_lbl_x:.1f}" y="{bat_y1+22:.1f}" font-size="11" font-weight="900" fill="#1e293b" text-anchor="middle">검정(−) 직결!</text>')

    # 2) YELLOW/WHITE WIRE (NTC) -> SHORT STUB + BLACK INSULATION TAPE CAP (UNUSED!)
    g.append(f'<line x1="{w_ntc_x:.1f}" y1="{bat_y1:.1f}" x2="{w_ntc_x:.1f}" y2="{bat_y1+20:.1f}" stroke="#eab308" stroke-width="4" stroke-linecap="round"/>')
    g.append(f'<rect x="{w_ntc_x-9:.1f}" y="{bat_y1+16:.1f}" width="18" height="12" rx="3" fill="#0f172a"/>')
    g.append(f'<text x="{w_ntc_x:.1f}" y="{bat_y1+39:.1f}" font-size="9.8" font-weight="800" fill="#a16207" text-anchor="middle">노랑선 안씀(테이프)</text>')

    # 3) RED WIRE (+) STRAIGHT DOWN from Battery -> SW1 Middle Pin (A21)!
    g.append(f'<polyline points="{w_red_x:.1f},{bat_y1:.1f} {w_red_x:.1f},{y_a:.1f}" fill="none" stroke="#39ff14" stroke-width="9" stroke-linecap="round" opacity="0.55"/>')
    g.append(f'<polyline points="{w_red_x:.1f},{bat_y1:.1f} {w_red_x:.1f},{y_a:.1f}" fill="none" stroke="#dc2626" stroke-width="4.2" stroke-linecap="round"/>')
    red_lbl_x = w_red_x + (-54 if mirrored else 54)
    g.append(f'<text x="{red_lbl_x:.1f}" y="{bat_y1+22:.1f}" font-size="11" font-weight="900" fill="#dc2626" text-anchor="middle">빨강(+) → A21</text>')

    # 4) SHORT RED JUMPER WIRE from SW1 A20 -> LoLin32 JST-PH (+) leg!
    wire_y = y_a - 22
    g.append(f'<polyline points="{x_a20:.1f},{y_a:.1f} {x_a20:.1f},{wire_y:.1f} {jp_plus_x:.1f},{wire_y:.1f} {jp_plus_x:.1f},{jp_leg_y-9:.1f}" fill="none" stroke="#39ff14" stroke-width="9" stroke-linecap="round" stroke-linejoin="round" opacity="0.55"/>')
    g.append(f'<polyline points="{x_a20:.1f},{y_a:.1f} {x_a20:.1f},{wire_y:.1f} {jp_plus_x:.1f},{wire_y:.1f} {jp_plus_x:.1f},{jp_leg_y-9:.1f}" fill="none" stroke="#dc2626" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')

    # Redraw crisp JST-PH label & +/- leg dots ON TOP
    g.append(f'<rect x="{jx0+10:.1f}" y="{jy0+3:.1f}" width="{jst_w-20:.1f}" height="17" rx="4" fill="#ffffff" fill-opacity="0.96"/>')
    g.append(f'<text x="{jst_cx:.1f}" y="{jy0+15:.1f}" font-size="11" font-weight="900" fill="#0f172a" text-anchor="middle">JST-PH</text>')
    g.append(f'<circle cx="{jp_plus_x:.1f}" cy="{jp_leg_y:.1f}" r="9.5" fill="#dc2626" stroke="#fff" stroke-width="1.5"/>')
    g.append(f'<text x="{jp_plus_x:.1f}" y="{jp_leg_y+4:.1f}" font-size="13" font-weight="900" fill="#fff" text-anchor="middle">+</text>')
    g.append(f'<circle cx="{jp_minus_x:.1f}" cy="{jp_leg_y:.1f}" r="9.5" fill="#1e293b" stroke="#fff" stroke-width="1.5"/>')
    g.append(f'<text x="{jp_minus_x:.1f}" y="{jp_leg_y+4:.1f}" font-size="13" font-weight="900" fill="#fff" text-anchor="middle">−</text>')

    # SW1 Body ON TOP of A20, A21, A22!
    sw_x0, sw_x1 = min(x_a20, x_a22) - 18, max(x_a20, x_a22) + 18
    g.append(f'<rect x="{sw_x0-5:.1f}" y="{y_a-19:.1f}" width="{sw_x1-sw_x0+10:.1f}" height="38" rx="10" fill="#39ff14" fill-opacity="0.35" stroke="#00c853" stroke-width="2.6"/>')
    g.append(f'<rect x="{sw_x0:.1f}" y="{y_a-14:.1f}" width="{sw_x1-sw_x0:.1f}" height="28" rx="7" fill="#059669" fill-opacity="{"0.45" if mirrored else "0.95"}" stroke="#064e3b" stroke-width="1.8"/>')

    # SW1 3 pins clearly labeled
    for px, lbl, bg in [
        (x_a20, "JST+", "#dc2626"),
        (x_a21, "배+",  "#b91c1c"),
        (x_a22, "비움", "#64748b"),
    ]:
        g.append(f'<circle cx="{px:.1f}" cy="{y_a:.1f}" r="12" fill="{bg}" stroke="#fff" stroke-width="1.8"/>')
        g.append(f'<text x="{px:.1f}" y="{y_a+3.6:.1f}" font-size="9" font-weight="900" fill="#fff" text-anchor="middle">{lbl}</text>')

    # Clear callout right below A22 saying "아무 선도 안 꽂음!"
    _, y_b_row = xy("B", 22)
    bx_note = min(x_a20, x_a22) - 14
    g.append(f'<rect x="{bx_note:.1f}" y="{y_b_row-13:.1f}" width="136" height="24" rx="6" fill="#f1f5f9" stroke="#64748b" stroke-width="1.4"/>')
    g.append(f'<text x="{bx_note+68:.1f}" y="{y_b_row+3:.1f}" font-size="10.2" font-weight="900" fill="#334155" text-anchor="middle">A22 = 아무 선도 연결 X!</text>')

    # Warning box on Row D
    _, y_d = xy("D", 20)
    g.append(f'<rect x="{bx_note:.1f}" y="{y_d-13:.1f}" width="136" height="24" rx="6" fill="#fffbeb" stroke="#d97706" stroke-width="1.4"/>')
    g.append(f'<text x="{bx_note+68:.1f}" y="{y_d+3:.1f}" font-size="10.2" font-weight="900" fill="#b45309" text-anchor="middle">⚠ A20~D20 비어있어야 OK</text>')

    return "\n".join(g)


def main() -> None:
    W, H = 1360, 845
    left = build_panel(
        48, 260, False,
        "① 앞면 (부품 꽂는 면 · Col 12 ~ 22)",
        "배터리에서 딱 2가닥만 연결! 검정(−)은 JST 직결, 빨강(+)만 스위치(A21→A20) 통과"
    )
    right = build_panel(
        708, 260, True,
        "② 뒷면 (뒤집어서 납땜하는 면 · Col 22 → 12)",
        "기판을 뒤집었을 때 모습 그대로! 왼쪽 끝 A22는 비우고, 가운데 A21·오른쪽 A20만 납땜"
    )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<defs><style>
  text {{ font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }}
</style></defs>
<rect width="{W}" height="{H}" fill="#f8fafc"/>
<text x="48" y="42" font-size="24" font-weight="900" fill="#0f172a">배터리 + 3핀 스위치 직관 배선도 (오른쪽 위 끝 A20 · A21 · A22)</text>
<text x="48" y="68" font-size="13" font-weight="700" fill="#475569">꼬아서 돌아가는 선 없이 직선 최단 연결! 3핀 스위치 끝 핀(A22)은 원래 아무것도 안 연결하는 OFF 빈 핀입니다.</text>

{left}
{right}

<!-- Bottom Intuitive Switch Principle + 3-Step Guide -->
<rect x="48" y="660" width="1264" height="158" rx="12" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.8"/>

<!-- Left half: Why A22 has NOTHING connected -->
<rect x="68" y="678" width="540" height="122" rx="10" fill="#ecfdf5" stroke="#10b981" stroke-width="1.6"/>
<text x="86" y="704" font-size="14" font-weight="900" fill="#065f46">Q. 스위치 오른쪽 끝 핀(A22 '비움')엔 왜 아무것도 안 꽂나요?</text>
<text x="86" y="730" font-size="12.5" font-weight="800" fill="#0f172a">• 3핀 스위치는 가운데(A21)를 왼쪽(A20)이나 오른쪽(A22) 중 하나에 붙입니다.</text>
<text x="86" y="754" font-size="12.5" font-weight="800" fill="#dc2626">• ◀ 왼쪽으로 밀면 (ON):  A21(배터리+) ━━ A20(JST+) 연결 → 전원 켜짐!</text>
<text x="86" y="778" font-size="12.5" font-weight="800" fill="#475569">• 오른쪽으로 밀면 ▶ (OFF): A21(배터리+) ━━ A22(선 없음!) → 전원 꺼짐!</text>

<!-- Right half: 3-line summary -->
<text x="636" y="704" font-size="14.5" font-weight="900" fill="#0f172a">진짜 끝! 딱 3가닥만 납땜하면 완료</text>
<text x="636" y="732" font-size="13" font-weight="800" fill="#dc2626">① 배터리 빨강(+)  ──▶  스위치 가운데 핀(A21)에 납땜</text>
<text x="636" y="758" font-size="13" font-weight="800" fill="#dc2626">② 스위치 안쪽 핀(A20) ──▶ 빨간 선 1가닥 ──▶ LoLin32 JST 오른쪽 다리(+)</text>
<text x="636" y="784" font-size="13" font-weight="800" fill="#1e293b">③ 배터리 검정(−)  ────────────────▶ LoLin32 JST 왼쪽 다리(−) 직결!</text>
</svg>"""

    svg_path = OUT_DIR / "11_battery_switch_top_right_zoom.svg"
    svg_path.write_text(svg, encoding="utf-8")
    print("WROTE:", svg_path)


if __name__ == "__main__":
    main()
