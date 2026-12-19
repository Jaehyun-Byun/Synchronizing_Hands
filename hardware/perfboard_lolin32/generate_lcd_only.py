"""GC9A01 Circular LCD ONLY Soldering Guide for WEMOS LoLin32 Lite 22x26 Perfboard.
Shows ONLY the left-side LCD wiring (Front + Back Mirrored) with zero motor clutter.
"""

from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent / "out"
OUT_DIR.mkdir(parents=True, exist_ok=True)

LOLIN_LEFT = [
    ("E", "13", False),
    ("F", "15", False),
    ("G", "2",  False),
    ("H", "0",  False),
    ("I", "4",  False),
    ("J", "16", False),
    ("K", "17", False),
    ("L", "5",  True),   # LCD_DC
    ("M", "18", True),   # LCD_SCL
    ("N", "23", True),   # LCD_SDA
    ("O", "19", True),   # LCD_CS
    ("P", "22", True),   # LCD_RST
    ("Q", "3V", True),   # +3.3V
]

LCD_SPI = [
    ("L", "DC",  "GPIO 5",  "#4338ca"),
    ("M", "SCL", "GPIO 18", "#0369a1"),
    ("N", "SDA", "GPIO 23", "#1d4ed8"),
    ("O", "CS",  "GPIO 19", "#0f766e"),
    ("P", "RST", "GPIO 22", "#7c3aed"),
]


def build_panel(ox: float, oy: float, mirrored: bool, title: str, subtitle: str) -> str:
    cols = list(range(1, 10))  # Col 1..9
    rows = [chr(ord("A") + i) for i in range(21)]  # A..U
    cell = 34.0
    pad_m = 30.0
    bw = (len(cols) - 1) * cell + 2 * pad_m
    bh = (len(rows) - 1) * cell + 2 * pad_m

    def xy(row: str, col: int):
        ri = rows.index(row)
        ci = (len(cols) - 1 - (col - 1)) if mirrored else (col - 1)
        return ox + pad_m + ci * cell, oy + pad_m + ri * cell

    g: list[str] = []
    g.append(f'<text x="{ox}" y="{oy - 36}" font-size="18" font-weight="900" fill="#0f172a">{title}</text>')
    g.append(f'<text x="{ox}" y="{oy - 14}" font-size="12" font-weight="700" fill="#475569">{subtitle}</text>')

    # Perfboard substrate
    bg = "#dfc596" if mirrored else "#e6cfa4"
    g.append(
        f'<rect x="{ox:.1f}" y="{oy:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="12" '
        f'fill="{bg}" stroke="#b89862" stroke-width="2.2"/>'
    )

    # Anti-short yellow moats: Col 2 (full height) and Row B (full width)
    x2, _ = xy("A", 2)
    _, ya = xy("A", 1)
    _, yu = xy("U", 1)
    g.append(f'<rect x="{x2-12:.1f}" y="{ya-12:.1f}" width="24" height="{yu-ya+24:.1f}" rx="6" fill="#fef08a" fill-opacity="0.52"/>')
    _, yb = xy("B", 1)
    x1, _ = xy("B", 1)
    x9, _ = xy("B", 9)
    g.append(f'<rect x="{min(x1,x9)-12:.1f}" y="{yb-11:.1f}" width="{abs(x9-x1)+24:.1f}" height="22" rx="6" fill="#fef08a" fill-opacity="0.52"/>')

    # Column & row labels
    for c in cols:
        cx, _ = xy("A", c)
        g.append(f'<text x="{cx:.1f}" y="{oy + 13:.1f}" font-size="10.5" font-weight="800" fill="#334155" text-anchor="middle">{c}</text>')
        g.append(f'<text x="{cx:.1f}" y="{oy + bh - 6:.1f}" font-size="10.5" font-weight="800" fill="#334155" text-anchor="middle">{c}</text>')
    for r in rows:
        _, ry = xy(r, 1)
        g.append(f'<text x="{ox + 12:.1f}" y="{ry + 4:.1f}" font-size="10.5" font-weight="800" fill="#334155" text-anchor="middle">{r}</text>')
        g.append(f'<text x="{ox + bw - 12:.1f}" y="{ry + 4:.1f}" font-size="10.5" font-weight="800" fill="#334155" text-anchor="middle">{r}</text>')

    # Copper pads grid
    for r in rows:
        for c in cols:
            px, py = xy(r, c)
            g.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.6" fill="#f7eed9" stroke="#b98a42" stroke-width="1.1"/>')
            g.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="1.8" fill="#7c5d2f"/>')

    # LoLin32 Lite left edge silhouette (Col 7..9, Rows E..Q)
    xe7, ye = xy("E", 7)
    xe9, yq = xy("Q", 9)
    lx0, lx1 = min(xe7, xe9) - 10, max(xe7, xe9) + 12
    g.append(
        f'<rect x="{lx0:.1f}" y="{ye-14:.1f}" width="{lx1-lx0:.1f}" height="{yq-ye+28:.1f}" rx="8" '
        f'fill="#1e293b" fill-opacity="0.12" stroke="#334155" stroke-width="1.6" stroke-dasharray="5,3"/>'
    )
    mid_body_x = (xe7 + xe9) / 2 + (14 if not mirrored else -14)
    g.append(f'<text x="{mid_body_x:.1f}" y="{(ye+yq)/2-14:.1f}" font-size="10.5" font-weight="900" fill="#1e293b" text-anchor="middle">LoLin32</text>')
    g.append(f'<text x="{mid_body_x:.1f}" y="{(ye+yq)/2+2:.1f}" font-size="9.5" font-weight="700" fill="#475569" text-anchor="middle">좌측 핀</text>')

    # ── EXISTING STAGE 1 RAILS (dimmed dashed so user knows what's already there) ──
    def poly(pts, col, lw=3.0, dash="", op=1.0):
        s = " ".join(f"{xy(r, c)[0]:.1f},{xy(r, c)[1]:.1f}" for r, c in pts)
        d = f'stroke-dasharray="{dash}"' if dash else ""
        g.append(f'<polyline points="{s}" fill="none" stroke="{col}" stroke-width="{lw}" stroke-linecap="round" stroke-linejoin="round" opacity="{op}" {d}/>')

    # Existing Stage 1 +3.3V: Q7 -> Q1 -> C1 -> C9 (continuing right to C22)
    poly([("Q", 7), ("Q", 1), ("C", 1), ("C", 9)], "#dc2626", lw=2.8, dash="6,4", op=0.48)
    # Existing Stage 1 -GND top jumper: A3 -> A9 (from A20)
    poly([("A", 3), ("A", 9)], "#1e293b", lw=2.8, dash="6,4", op=0.48)

    # ── NEW LCD-ONLY WIRES TO SOLDER NOW (vivid solid + glow!) ──
    # 1) +3.3V extension: Q1 -> R1 -> T1
    poly([("Q", 1), ("R", 1), ("T", 1)], "#fecaca", lw=9.5, op=0.85)
    poly([("Q", 1), ("R", 1), ("T", 1)], "#dc2626", lw=4.2, op=1.0)
    # 2) -GND vertical drop: A3 -> S3
    poly([("A", 3), ("S", 3)], "#cbd5e1", lw=9.5, op=0.85)
    poly([("A", 3), ("S", 3)], "#0f172a", lw=4.2, op=1.0)
    # 3) 5 SPI horizontal jumpers: Col 7 -> Col 5 (Rows L..P)
    for r, name, gpio, col in LCD_SPI:
        poly([(r, 7), (r, 5)], "#fde68a", lw=8.5, op=0.55)
        poly([(r, 7), (r, 5)], col, lw=3.8, op=1.0)

    # Draw LoLin32 Left Pins on Col 7
    for r, lbl, used in LOLIN_LEFT:
        px, py = xy(r, 7)
        stroke = "#0f172a" if used else "#94a3b8"
        fill = "#ffffff" if used else "#f1f5f9"
        g.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6.8" fill="{fill}" stroke="{stroke}" stroke-width="{2.0 if used else 1.2}"/>')
        g.append(f'<text x="{px:.1f}" y="{py+0.4:.1f}" font-size="8.2" font-weight="900" fill="{stroke}" text-anchor="middle" dominant-baseline="central">{lbl}</text>')

    # Solder Joint Badges for NEW LCD plug-in pads!
    def badge(r: str, c: int, txt: str, bg_c: str, rad: float = 9.0):
        px, py = xy(r, c)
        g.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{rad}" fill="{bg_c}" stroke="#ffffff" stroke-width="1.8"/>')
        g.append(f'<text x="{px:.1f}" y="{py+0.4:.1f}" font-size="8.0" font-weight="900" fill="#ffffff" text-anchor="middle" dominant-baseline="central">{txt}</text>')

    # SPI socket pads (Col 5, L..P)
    for r, name, gpio, col in LCD_SPI:
        badge(r, 5, name, col, rad=10.5)
        px, py = xy(r, 5)
        # Compact callout on the Col 4 / Col 6 free side -> place on Col 4 side (between Col 3 and Col 5)
        tx = px + 14 if mirrored else px - 14
        anc = "start" if mirrored else "end"
        g.append(f'<text x="{tx:.1f}" y="{py+0.5:.1f}" font-size="9.2" font-weight="900" fill="{col}" text-anchor="{anc}" dominant-baseline="central">{r}5</text>')

    # Power socket pads (R1=VCC+, S3=GND-, T1=BL+)
    badge("R", 1, "+", "#dc2626", rad=10.0)
    badge("S", 3, "−", "#0f172a", rad=10.0)
    badge("T", 1, "BL", "#ea580c", rad=10.0)

    # Joint dots on Q1 and A3 (where new wires tap into existing Stage 1 rails)
    for r, c, col in [("Q", 1, "#dc2626"), ("A", 3, "#0f172a")]:
        px, py = xy(r, c)
        g.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6.2" fill="{col}" stroke="#fff" stroke-width="1.5"/>')

    # Clean floating callout tags inside bottom empty area (Col 5..9, Rows R..U)
    x_tag_l, y_r = xy("R", 5)
    x_tag_r, y_t = xy("T", 9)
    tx0 = min(x_tag_l, x_tag_r) - 10
    g.append(f'<rect x="{tx0:.1f}" y="{y_r-14:.1f}" width="154" height="106" rx="8" fill="#ffffff" fill-opacity="0.95" stroke="#cbd5e1" stroke-width="1.4"/>')
    g.append(f'<text x="{tx0+10:.1f}" y="{y_r+4:.1f}" font-size="10.2" font-weight="900" fill="#0f172a">LCD 전원 3구멍</text>')
    g.append(f'<text x="{tx0+10:.1f}" y="{y_r+24:.1f}" font-size="9.8" font-weight="800" fill="#dc2626">• R1 : VCC (+3.3V)</text>')
    g.append(f'<text x="{tx0+10:.1f}" y="{y_r+44:.1f}" font-size="9.8" font-weight="800" fill="#0f172a">• S3 : GND (−)</text>')
    g.append(f'<text x="{tx0+10:.1f}" y="{y_r+64:.1f}" font-size="9.8" font-weight="800" fill="#ea580c">• T1 : BLK (있을 때만)</text>')
    g.append(f'<text x="{tx0+10:.1f}" y="{y_r+83:.1f}" font-size="8.8" font-weight="700" fill="#64748b">※ Col 2(노란띠) 비우기!</text>')

    # Clean pill label for A20 -> A3 GND tap right on Row A (Col 5..8)
    xa5, ya_row = xy("A", 5)
    xa8, _ = xy("A", 8)
    px_mid = (xa5 + xa8) / 2
    g.append(f'<rect x="{px_mid-54:.1f}" y="{ya_row-9:.1f}" width="108" height="18" rx="5" fill="#1e293b"/>')
    g.append(f'<text x="{px_mid:.1f}" y="{ya_row+0.5:.1f}" font-size="8.8" font-weight="800" fill="#ffffff" text-anchor="middle" dominant-baseline="central">A20(−GND) 연결</text>')
    g.append(f'<text x="{x2:.1f}" y="{yu+15:.1f}" font-size="8.5" font-weight="900" fill="#a16207" text-anchor="middle">빈칸</text>')

    return "\n".join(g)


def main() -> None:
    W, H = 1360, 1030
    front = build_panel(
        48, 134, False,
        "① 앞면 (부품면 · 위에서 본 모습)",
        "좌측 Col 1→9 · 점선=기존 전원 · 굵은 선=LCD 추가",
    )
    back = build_panel(
        446, 134, True,
        "② 뒷면 (납땜면 · 좌우 반전)",
        "기판 뒤집어 Col 9(좌)→Col 1(우) · 그대로 납땜!",
    )

    # Right column: GC9A01 Pinout Card + Step-by-step Checklist
    rx = 852
    right_card = f"""
    <!-- GC9A01 Circular LCD Visual & Pin Mapping Table -->
    <rect x="{rx}" y="124" width="460" height="456" rx="14" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.8"/>
    <text x="{rx+22}" y="156" font-size="16" font-weight="900" fill="#0f172a">GC9A01 원형 LCD 1:1 배선표</text>
    <text x="{rx+22}" y="177" font-size="11.5" font-weight="700" fill="#64748b">모듈마다 핀 이름이 조금씩 다를 수 있어 별칭도 같이 표기</text>

    <!-- Table Header -->
    <rect x="{rx+18}" y="192" width="424" height="30" rx="6" fill="#f1f5f9"/>
    <text x="{rx+32}" y="211" font-size="11.5" font-weight="800" fill="#334155">LCD 핀 이름</text>
    <text x="{rx+186}" y="211" font-size="11.5" font-weight="800" fill="#334155">퍼프보드 구멍</text>
    <text x="{rx+296}" y="211" font-size="11.5" font-weight="800" fill="#334155">LoLin32 핀</text>

    <!-- 8 Rows -->
    {"".join(
        f'<line x1="{rx+20}" y1="{226+i*42}" x2="{rx+440}" y2="{226+i*42}" stroke="#e2e8f0" stroke-width="1"/>'
        f'<circle cx="{rx+34}" cy="{247+i*42}" r="6.5" fill="{col}"/>'
        f'<text x="{rx+48}" y="{251+i*42}" font-size="12.5" font-weight="900" fill="#0f172a">{lcd_pin}</text>'
        f'<rect x="{rx+184}" y="{234+i*42}" width="84" height="24" rx="6" fill="{bg_c}" stroke="{col}" stroke-width="1.2"/>'
        f'<text x="{rx+226}" y="{250+i*42}" font-size="12" font-weight="900" fill="{col}" text-anchor="middle">{pad}</text>'
        f'<text x="{rx+296}" y="{251+i*42}" font-size="12" font-weight="700" fill="#334155">{mcu}</text>'
        for i, (lcd_pin, pad, mcu, col, bg_c) in enumerate([
            ("VCC (+3.3V)",     "R1",  "3V (Q7→Q1→R1)", "#dc2626", "#fef2f2"),
            ("GND (−)",         "S3",  "G (A20→A3→S3)", "#0f172a", "#f1f5f9"),
            ("SCL / SCK / CLK", "M5",  "GPIO 18 (M7)",  "#0369a1", "#f0f9ff"),
            ("SDA / MOSI",      "N5",  "GPIO 23 (N7)",  "#1d4ed8", "#eff6ff"),
            ("DC",              "L5",  "GPIO 5  (L7)",  "#4338ca", "#eef2ff"),
            ("CS",              "O5",  "GPIO 19 (O7)",  "#0f766e", "#f0fdfa"),
            ("RST / RES",       "P5",  "GPIO 22 (P7)",  "#7c3aed", "#f5f3ff"),
            ("BLK / BL (선택)", "T1",  "+3.3V (8핀만)", "#ea580c", "#fff7ed"),
        ])
    )}

    <!-- Step-by-Step Soldering Order Box -->
    <rect x="{rx}" y="598" width="460" height="264" rx="14" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.8"/>
    <text x="{rx+22}" y="630" font-size="16" font-weight="900" fill="#0f172a">LCD만 딱 3단계 납땜 순서 (부품 추가 0개!)</text>

    <rect x="{rx+18}" y="646" width="424" height="58" rx="9" fill="#fef2f2" stroke="#fca5a5" stroke-width="1.3"/>
    <text x="{rx+32}" y="669" font-size="12.5" font-weight="900" fill="#b91c1c">1단계 · 빨강(+3.3V) 3칸만 아래로 연장</text>
    <text x="{rx+32}" y="691" font-size="11.5" font-weight="700" fill="#334155">기존 Q1 → R1 → T1 일직선 연장 (R1=VCC, T1=BLK)</text>

    <rect x="{rx+18}" y="714" width="424" height="58" rx="9" fill="#f8fafc" stroke="#94a3b8" stroke-width="1.3"/>
    <text x="{rx+32}" y="737" font-size="12.5" font-weight="900" fill="#0f172a">2단계 · 검정(−GND) 왼쪽 3열 내려오기</text>
    <text x="{rx+32}" y="759" font-size="11.5" font-weight="700" fill="#334155">상단 A20 → A3 확인 후, A3 → S3 직선 연결 (Col 2 빈칸!)</text>

    <rect x="{rx+18}" y="782" width="424" height="64" rx="9" fill="#eff6ff" stroke="#93c5fd" stroke-width="1.3"/>
    <text x="{rx+32}" y="805" font-size="12.5" font-weight="900" fill="#1d4ed8">3단계 · SPI 신호 5가닥 가로 2칸씩 납땜</text>
    <text x="{rx+32}" y="827" font-size="11.5" font-weight="700" fill="#334155">L7→L5(DC), M7→M5(SCL), N7→N5(SDA), O7→O5(CS), P7→P5(RST)</text>
    """

    # Bottom caution banner
    bottom = """
    <rect x="48" y="892" width="1264" height="114" rx="12" fill="#fffbeb" stroke="#f59e0b" stroke-width="1.8"/>
    <text x="72" y="920" font-size="14" font-weight="900" fill="#92400e">⚠ LCD 납땜 전 필수 체크 3가지 (진동모터 U~Z 구역은 전부 건너뛰면 됩니다!)</text>
    <text x="72" y="944" font-size="12.2" font-weight="700" fill="#1e293b">① 전원 전압: GC9A01은 반드시 +3.3V(R1)에 연결! 7핀 모듈(BLK 없음)이면 T1은 비워둬도 백라이트 자동 ON, 8핀 모듈(BLK 있음)이면 T1 연결.</text>
    <text x="72" y="968" font-size="12.2" font-weight="700" fill="#1e293b">② 누선 방지: Col 1(+3.3V)과 Col 3(−GND) 사이의 Col 2(노란 띠), 그리고 Row A(−GND)와 Row C(+3.3V) 사이의 Row B는 절대 비워두세요.</text>
    <text x="72" y="992" font-size="12.2" font-weight="700" fill="#1e293b">③ 통전 전 육안 확인: L5~P5 옆에 LoLin32 핀(L7~P7)과 납이 이웃 줄끼리 안 붙었는지, R1(+)과 S3(−)가 완전히 떨어졌는지 확인 후 전원 ON!</text>
    """

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<defs><style>text {{ font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }}</style></defs>
<rect x="0" y="0" width="{W}" height="{H}" fill="#f8fafc"/>
<text x="48" y="42" font-size="24" font-weight="900" fill="#0f172a">GC9A01 원형 LCD만 추가 납땜 확대도 (WEMOS LoLin32 Lite 22×26)</text>
<text x="48" y="66" font-size="13" font-weight="700" fill="#475569">진동모터 부품 없이 LCD 7~8핀만 추가 · 부품 추가 0개 · 기존 Stage 1 센서/배터리와 100% 비간섭</text>
{front}
{back}
{right_card}
{bottom}
</svg>"""

    svg_path = OUT_DIR / "12_lcd_only_zoom.svg"
    svg_path.write_text(svg, encoding="utf-8")
    print("WROTE:", svg_path)


if __name__ == "__main__":
    main()
