"""Mirrored BACK-SIDE Breadboard Wiring Diagram: GC9A01 Circular Watch LCD <-> WEMOS LoLin32 Lite.
Flipping left-right so pin labels printed on the back of LoLin32 Lite & GC9A01 match 1:1!
  - LoLin32 Lite BACK: USB top-right, JST top-left; Left col = G..VP, Right col = 13..3V (5,18,23,19,22,3V)
  - GC9A01 LCD BACK: Circular PCB back with pin header on the right side facing LoLin32!
"""

from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent / "out"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# On BACK view (mirrored left <-> right):
# Left column of LoLin32 = G..VP, Right column of LoLin32 = 13..3V!
BACK_LEFT_PINS = ["G", "12", "14", "27", "26", "25", "33", "32", "35*", "34*", "EN", "VN", "VP"]
BACK_RIGHT_PINS = ["13", "15", "2", "0", "4", "16", "17", "5", "18", "23", "19", "22", "3V"]

LCD_PINS = [
    ("VCC", "3V (+3.3V)",     "#dc2626"),
    ("GND", "G (−GND)",       "#0f172a"),
    ("SCL", "18 (SCK/CLK)",   "#0369a1"),
    ("SDA", "23 (MOSI)",      "#1d4ed8"),
    ("DC",  "5",              "#4338ca"),
    ("CS",  "19",             "#0f766e"),
    ("RST", "22 (RES)",       "#7c3aed"),
    ("BLK", "3V (8핀만 선택)", "#ea580c"),
]


def main() -> None:
    W, H = 1240, 820
    g: list[str] = []

    # Title
    g.append('<text x="40" y="42" font-size="23" font-weight="900" fill="#0f172a">GC9A01 원형 시계 LCD · 뒷면 배선도 (좌우 반전 · 핀 글씨 보이는 면)</text>')
    g.append('<text x="40" y="66" font-size="13" font-weight="700" fill="#475569">기판 뒷면을 보며 꽂을 때 그대로 따라 하세요 · LoLin32 뒷면 기준: USB 오른쪽 위 / G 왼쪽 맨 위 / 5·18·23·19·22·3V 오른쪽 아래!</text>')

    # ── LEFT: GC9A01 1.28" Circular LCD (BACK SIDE — PCB with silkscreen pins on RIGHT edge) ──
    lcd_cx, lcd_cy = 248, 290
    g.append(f'<rect x="{lcd_cx+32}" y="{lcd_cy-108}" width="118" height="216" rx="10" fill="#1e3a8a" stroke="#172554" stroke-width="2"/>')
    g.append(f'<circle cx="{lcd_cx}" cy="{lcd_cy}" r="126" fill="#1e3a8a" stroke="#172554" stroke-width="2.2"/>')
    # Back PCB IC/flex detail
    g.append(f'<circle cx="{lcd_cx}" cy="{lcd_cy}" r="102" fill="#1d4ed8" stroke="#3b82f6" stroke-width="1.5" stroke-dasharray="5,4"/>')
    g.append(f'<rect x="{lcd_cx-48}" y="{lcd_cy-34}" width="96" height="68" rx="8" fill="#0f172a" stroke="#64748b" stroke-width="1.5"/>')
    g.append(f'<text x="{lcd_cx}" y="{lcd_cy-6}" font-size="14" font-weight="900" fill="#ffffff" text-anchor="middle">GC9A01 뒷면</text>')
    g.append(f'<text x="{lcd_cx}" y="{lcd_cy+14}" font-size="11" font-weight="700" fill="#93c5fd" text-anchor="middle">기판 뒤쪽 (핀 글씨면)</text>')

    # 8-pin header on RIGHT edge of LCD back
    lcd_pin_pos = {}
    hdr_x = lcd_cx + 134
    hdr_y0 = lcd_cy - 88
    hdr_dy = 25.0
    for idx, (pname, _, col) in enumerate(LCD_PINS):
        py = hdr_y0 + idx * hdr_dy
        g.append(f'<circle cx="{hdr_x}" cy="{py}" r="5.2" fill="#f8fafc" stroke="{col}" stroke-width="2.2"/>')
        g.append(f'<text x="{hdr_x-12}" y="{py+3.8}" font-size="11" font-weight="900" fill="#ffffff" text-anchor="end">{pname}</text>')
        lcd_pin_pos[pname] = (hdr_x + 6, py)

    # ── RIGHT: Breadboard with LoLin32 Lite (BACK SIDE — mirrored!) ──
    bb_x, bb_y, bb_w, bb_h = 766, 102, 430, 520
    g.append(f'<rect x="{bb_x}" y="{bb_y}" width="{bb_w}" height="{bb_h}" rx="14" fill="#ffffff" stroke="#cbd5e1" stroke-width="2"/>')
    g.append(f'<text x="{bb_x+20}" y="{bb_y+26}" font-size="13" font-weight="900" fill="#334155">LoLin32 Lite 뒷면 (USB 오른쪽 위 · 반전)</text>')

    # Breadboard power rail on RIGHT (+3.3V red, -GND blue)
    rail_x_p = bb_x + bb_w - 26
    rail_x_m = bb_x + bb_w - 48
    g.append(f'<line x1="{rail_x_p}" y1="{bb_y+54}" x2="{rail_x_p}" y2="{bb_y+bb_h-24}" stroke="#ef4444" stroke-width="2" opacity="0.45"/>')
    g.append(f'<line x1="{rail_x_m}" y1="{bb_y+54}" x2="{rail_x_m}" y2="{bb_y+bb_h-24}" stroke="#2563eb" stroke-width="2" opacity="0.45"/>')
    g.append(f'<text x="{rail_x_p}" y="{bb_y+46}" font-size="11" font-weight="900" fill="#dc2626" text-anchor="middle">+</text>')
    g.append(f'<text x="{rail_x_m}" y="{bb_y+46}" font-size="11" font-weight="900" fill="#1d4ed8" text-anchor="middle">−</text>')

    # Draw LoLin32 Lite BACK PCB
    mcu_x, mcu_y, mcu_w, mcu_h = bb_x + 120, bb_y + 56, 178, 436
    g.append(f'<rect x="{mcu_x}" y="{mcu_y}" width="{mcu_w}" height="{mcu_h}" rx="10" fill="#1e293b" stroke="#0f172a" stroke-width="2.2"/>')
    # JST top-left & USB top-right (mirrored!)
    g.append(f'<rect x="{mcu_x+22}" y="{mcu_y-6}" width="32" height="18" rx="3" fill="#f8fafc" stroke="#64748b" stroke-width="1.4"/>')
    g.append(f'<text x="{mcu_x+38}" y="{mcu_y+5}" font-size="8" font-weight="900" fill="#334155" text-anchor="middle">JST</text>')
    g.append(f'<rect x="{mcu_x+118}" y="{mcu_y-8}" width="38" height="20" rx="3" fill="#94a3b8" stroke="#475569" stroke-width="1.4"/>')
    g.append(f'<text x="{mcu_x+137}" y="{mcu_y+5}" font-size="8.5" font-weight="900" fill="#0f172a" text-anchor="middle">USB</text>')
    # Back silkscreen badge
    g.append(f'<rect x="{mcu_x+42}" y="{mcu_y+136}" width="94" height="90" rx="8" fill="#334155" stroke="#64748b" stroke-width="1.4"/>')
    g.append(f'<text x="{mcu_x+89}" y="{mcu_y+174}" font-size="11.5" font-weight="900" fill="#f8fafc" text-anchor="middle">LoLin32</text>')
    g.append(f'<text x="{mcu_x+89}" y="{mcu_y+194}" font-size="10.5" font-weight="800" fill="#fde047" text-anchor="middle">뒷면 (BACK)</text>')

    pin_y0 = mcu_y + 42
    pin_dy = 30.5
    left_pin_pos = {}
    right_pin_pos = {}

    for i in range(13):
        py = pin_y0 + i * pin_dy
        for k in range(3):
            hx = mcu_x - 16 - k * 14
            g.append(f'<rect x="{hx-3}" y="{py-3}" width="6" height="6" rx="1.2" fill="#e2e8f0" stroke="#94a3b8" stroke-width="0.8"/>')
        for k in range(3):
            hx = mcu_x + mcu_w + 16 + k * 14
            g.append(f'<rect x="{hx-3}" y="{py-3}" width="6" height="6" rx="1.2" fill="#e2e8f0" stroke="#94a3b8" stroke-width="0.8"/>')

        # Left column on BACK = G..VP
        lp = BACK_LEFT_PINS[i]
        lx = mcu_x + 12
        used_l = lp == "G"
        g.append(f'<circle cx="{lx}" cy="{py}" r="5.2" fill="{"#fde047" if used_l else "#64748b"}" stroke="#fff" stroke-width="1.2"/>')
        g.append(f'<text x="{lx+12}" y="{py+3.5}" font-size="10.5" font-weight="{"900" if used_l else "600"}" fill="{"#ffffff" if used_l else "#94a3b8"}">{lp}</text>')
        left_pin_pos[lp] = (mcu_x - 30, py)

        # Right column on BACK = 13..3V
        rp = BACK_RIGHT_PINS[i]
        rx = mcu_x + mcu_w - 12
        used_r = rp in ("5", "18", "23", "19", "22", "3V")
        g.append(f'<circle cx="{rx}" cy="{py}" r="5.2" fill="{"#fde047" if used_r else "#64748b"}" stroke="#fff" stroke-width="1.2"/>')
        g.append(f'<text x="{rx-12}" y="{py+3.5}" font-size="10.5" font-weight="{"900" if used_r else "600"}" fill="{"#ffffff" if used_r else "#94a3b8"}" text-anchor="end">{rp}</text>')
        right_pin_pos[rp] = (mcu_x + mcu_w + 30, py)

    # ── MIRRORED CLEAN JUMPER WIRES ──
    def route_wire(pts, col, label_txt=None, lx=None, ly=None):
        s = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        g.append(f'<polyline points="{s}" fill="none" stroke="#ffffff" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round" opacity="0.85"/>')
        g.append(f'<polyline points="{s}" fill="none" stroke="{col}" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>')
        g.append(f'<circle cx="{pts[0][0]:.1f}" cy="{pts[0][1]:.1f}" r="4.5" fill="{col}" stroke="#fff" stroke-width="1.2"/>')
        g.append(f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="4.5" fill="{col}" stroke="#fff" stroke-width="1.2"/>')
        if label_txt and lx is not None and ly is not None:
            tw = len(label_txt) * 7.2 + 16
            g.append(f'<rect x="{lx - tw/2:.1f}" y="{ly - 10:.1f}" width="{tw:.1f}" height="20" rx="6" fill="#ffffff" stroke="{col}" stroke-width="1.4"/>')
            g.append(f'<text x="{lx:.1f}" y="{ly+3.8:.1f}" font-size="10.2" font-weight="900" fill="{col}" text-anchor="middle">{label_txt}</text>')

    # 1) GND: Left-top G -> straight across top corridor -> LCD GND
    gx, gy = left_pin_pos["G"]
    lgx, lgy = lcd_pin_pos["GND"]
    route_wire([(gx, gy), (620, gy), (620, lgy), (lgx, lgy)], "#0f172a", "G → GND", 688, gy)

    # 2) 5 SPI wires from Right bottom (5, 18, 23, 19, 22) -> right margin -> under bottom -> middle corridor -> LCD pins!
    spi_routes = [
        ("5",  "DC",  "#4338ca", 0, "5 → DC"),
        ("18", "SCL", "#0369a1", 1, "18 → SCL"),
        ("23", "SDA", "#1d4ed8", 2, "23 → SDA"),
        ("19", "CS",  "#0f766e", 3, "19 → CS"),
        ("22", "RST", "#7c3aed", 4, "22 → RST"),
    ]
    for mcu_p, lcd_p, col, k, tag in spi_routes:
        mx, my = right_pin_pos[mcu_p]
        tx, ty = lcd_pin_pos[lcd_p]
        rx_lane = bb_x + bb_w - 70 - k * 9
        bot_y = bb_y + bb_h + 18 + k * 15
        mid_x = 685 - k * 34
        route_wire([(mx, my), (rx_lane, my), (rx_lane, bot_y), (mid_x, bot_y), (mid_x, ty), (tx, ty)], col, tag, 498, ty)

    # 3) +3.3V (3V) -> Right red + rail -> top -> LCD VCC & BLK!
    vx, vy = right_pin_pos["3V"]
    lvx, lvy = lcd_pin_pos["VCC"]
    lbx, lby = lcd_pin_pos["BLK"]
    route_wire([(vx, vy), (rail_x_p, vy)], "#dc2626")
    top_v_y = bb_y + 12
    route_wire([(rail_x_p, vy), (rail_x_p, top_v_y), (535, top_v_y), (535, lvy), (lvx, lvy)], "#dc2626", "3V → VCC (+3.3V)", 665, top_v_y)
    route_wire([(535, lby), (lbx, lby)], "#ea580c", "3V → BLK (8핀만)", 498, lby)
    g.append(f'<line x1="535" y1="{lvy}" x2="535" y2="{lby}" stroke="#ea580c" stroke-width="2.4" stroke-dasharray="5,3"/>')
    g.append(f'<circle cx="535" cy="{lvy}" r="4.5" fill="#dc2626" stroke="#fff" stroke-width="1.2"/>')

    # ── BOTTOM LEFT: Clean 1:1 Wiring Table (Mirrored layout balance) ──
    tx0, ty0 = 40, 456
    g.append(f'<rect x="{tx0}" y="{ty0}" width="415" height="330" rx="12" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.8"/>')
    g.append(f'<text x="{tx0+18}" y="{ty0+28}" font-size="14.5" font-weight="900" fill="#0f172a">뒷면 기준 1:1 연결표 (핀 글씨 대조!)</text>')
    for i, (lp, mp, col) in enumerate(LCD_PINS):
        ry = ty0 + 54 + i * 28
        g.append(f'<circle cx="{tx0+26}" cy="{ry-4}" r="5.5" fill="{col}"/>')
        g.append(f'<text x="{tx0+40}" y="{ry}" font-size="12.5" font-weight="900" fill="#0f172a">LCD {lp}</text>')
        g.append(f'<text x="{tx0+145}" y="{ry}" font-size="12" font-weight="700" fill="#64748b">────▶</text>')
        g.append(f'<text x="{tx0+205}" y="{ry}" font-size="12.5" font-weight="900" fill="{col}">LoLin32 {mp}</text>')

    g.append(f'<rect x="{tx0+16}" y="{ty0+274}" width="383" height="42" rx="8" fill="#fef2f2" stroke="#fca5a5" stroke-width="1.2"/>')
    g.append(f'<text x="{tx0+28}" y="{ty0+292}" font-size="11" font-weight="900" fill="#b91c1c">⚠ 뒷면 방향 주의: USB가 오른쪽 위로 가도록 뒤집으세요!</text>')
    g.append(f'<text x="{tx0+28}" y="{ty0+308}" font-size="10.5" font-weight="700" fill="#7f1d1d">VCC/BLK는 반드시 3V(+3.3V) · 7핀 모듈이면 BLK 생략</text>')

    # Bottom-right tip
    g.append('<rect x="484" y="724" width="712" height="62" rx="10" fill="#eff6ff" stroke="#93c5fd" stroke-width="1.5"/>')
    g.append('<text x="504" y="749" font-size="12.5" font-weight="900" fill="#1e40af">💡 뒷면 확인 포인트</text>')
    g.append('<text x="504" y="772" font-size="11.5" font-weight="700" fill="#1e293b">뒷면에서는 LoLin32 오른쪽 아래 6핀(5·18·23·19·22·3V)과 왼쪽 맨 위 G 핀을 쓰면 앞면 배선과 100% 일치합니다!</text>')

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<defs><style>text {{ font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }}</style></defs>
<rect width="{W}" height="{H}" fill="#f8fafc"/>
{"".join(g)}
</svg>'''

    svg_path = OUT_DIR / "14_lcd_breadboard_back.svg"
    svg_path.write_text(svg, encoding="utf-8")
    print("WROTE:", svg_path)


if __name__ == "__main__":
    main()
