"""Intuitive FRONT Breadboard Wiring Diagram: WEMOS LoLin32 Lite <-> 7-Pin GC9A01 Circular Watch LCD.
Exact physical 7-pin order on user's GC9A01 (Top to Bottom):
  1. RST -> GPIO 22
  2. CS  -> GPIO 19
  3. DC  -> GPIO 5
  4. SDA -> GPIO 23
  5. SCL -> GPIO 18
  6. GND -> G (-GND)
  7. VCC -> 3V (+3.3V)
"""

from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent / "out"
OUT_DIR.mkdir(parents=True, exist_ok=True)

LEFT_PINS = ["13", "15", "2", "0", "4", "16", "17", "5", "18", "23", "19", "22", "3V"]
RIGHT_PINS = ["G", "12", "14", "27", "26", "25", "33", "32", "35*", "34*", "EN", "VN", "VP"]

# User's exact 7-pin GC9A01 order from TOP to BOTTOM!
LCD_PINS = [
    ("RST", "22",       "#7c3aed"),
    ("CS",  "19",       "#0f766e"),
    ("DC",  "5",        "#4338ca"),
    ("SDA", "23",       "#1d4ed8"),
    ("SCL", "18",       "#0369a1"),
    ("GND", "G (−GND)", "#0f172a"),
    ("VCC", "3V (+3.3V)", "#dc2626"),
]


def main() -> None:
    W, H = 1240, 820
    g: list[str] = []

    # Title
    g.append('<text x="40" y="42" font-size="23" font-weight="900" fill="#0f172a">GC9A01 7핀 원형 시계 LCD · 앞면 브레드보드 배선도 (LoLin32 Lite)</text>')
    g.append('<text x="40" y="66" font-size="13" font-weight="700" fill="#475569">실물 7핀 순서(위→아래: RST · CS · DC · SDA · SCL · GND · VCC) 반영 · 저항 0개 · 점퍼선 딱 7가닥!</text>')

    # ── LEFT: Breadboard with LoLin32 Lite ──
    bb_x, bb_y, bb_w, bb_h = 44, 102, 430, 520
    g.append(f'<rect x="{bb_x}" y="{bb_y}" width="{bb_w}" height="{bb_h}" rx="14" fill="#ffffff" stroke="#cbd5e1" stroke-width="2"/>')
    g.append(f'<text x="{bb_x+20}" y="{bb_y+26}" font-size="13" font-weight="900" fill="#334155">브레드보드 앞면 (LoLin32 Lite · USB 위쪽)</text>')

    # Left power rails
    rail_x_p = bb_x + 26
    rail_x_m = bb_x + 48
    g.append(f'<line x1="{rail_x_p}" y1="{bb_y+54}" x2="{rail_x_p}" y2="{bb_y+bb_h-24}" stroke="#ef4444" stroke-width="2" opacity="0.45"/>')
    g.append(f'<line x1="{rail_x_m}" y1="{bb_y+54}" x2="{rail_x_m}" y2="{bb_y+bb_h-24}" stroke="#2563eb" stroke-width="2" opacity="0.45"/>')
    g.append(f'<text x="{rail_x_p}" y="{bb_y+46}" font-size="11" font-weight="900" fill="#dc2626" text-anchor="middle">+</text>')
    g.append(f'<text x="{rail_x_m}" y="{bb_y+46}" font-size="11" font-weight="900" fill="#1d4ed8" text-anchor="middle">−</text>')

    # LoLin32 Lite PCB
    mcu_x, mcu_y, mcu_w, mcu_h = bb_x + 132, bb_y + 56, 178, 436
    g.append(f'<rect x="{mcu_x}" y="{mcu_y}" width="{mcu_w}" height="{mcu_h}" rx="10" fill="#1e293b" stroke="#0f172a" stroke-width="2.2"/>')
    g.append(f'<rect x="{mcu_x+22}" y="{mcu_y-8}" width="38" height="20" rx="3" fill="#94a3b8" stroke="#475569" stroke-width="1.4"/>')
    g.append(f'<text x="{mcu_x+41}" y="{mcu_y+5}" font-size="8.5" font-weight="900" fill="#0f172a" text-anchor="middle">USB</text>')
    g.append(f'<rect x="{mcu_x+124}" y="{mcu_y-6}" width="32" height="18" rx="3" fill="#f8fafc" stroke="#64748b" stroke-width="1.4"/>')
    g.append(f'<text x="{mcu_x+140}" y="{mcu_y+5}" font-size="8" font-weight="900" fill="#334155" text-anchor="middle">JST</text>')
    g.append(f'<rect x="{mcu_x+44}" y="{mcu_y+124}" width="90" height="114" rx="6" fill="#cbd5e1" stroke="#64748b" stroke-width="1.5"/>')
    g.append(f'<text x="{mcu_x+89}" y="{mcu_y+174}" font-size="11" font-weight="900" fill="#1e293b" text-anchor="middle">ESP32</text>')
    g.append(f'<text x="{mcu_x+89}" y="{mcu_y+192}" font-size="9.5" font-weight="700" fill="#475569" text-anchor="middle">LoLin32 Lite</text>')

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

        lp = LEFT_PINS[i]
        lx = mcu_x + 12
        used_l = lp in ("5", "18", "23", "19", "22", "3V")
        g.append(f'<circle cx="{lx}" cy="{py}" r="5.2" fill="{"#fde047" if used_l else "#64748b"}" stroke="#fff" stroke-width="1.2"/>')
        g.append(f'<text x="{lx+12}" y="{py+3.5}" font-size="10.5" font-weight="{"900" if used_l else "600"}" fill="{"#ffffff" if used_l else "#94a3b8"}">{lp}</text>')
        left_pin_pos[lp] = (mcu_x - 30, py)

        rp = RIGHT_PINS[i]
        rx = mcu_x + mcu_w - 12
        used_r = rp == "G"
        g.append(f'<circle cx="{rx}" cy="{py}" r="5.2" fill="{"#fde047" if used_r else "#64748b"}" stroke="#fff" stroke-width="1.2"/>')
        g.append(f'<text x="{rx-12}" y="{py+3.5}" font-size="10.5" font-weight="{"900" if used_r else "600"}" fill="{"#ffffff" if used_r else "#94a3b8"}" text-anchor="end">{rp}</text>')
        right_pin_pos[rp] = (mcu_x + mcu_w + 30, py)

    # ── RIGHT: 7-Pin GC9A01 Circular Watch LCD (FRONT) ──
    lcd_cx, lcd_cy = 965, 290
    g.append(f'<rect x="{lcd_cx-150}" y="{lcd_cy-106}" width="118" height="212" rx="10" fill="#1d4ed8" stroke="#1e3a8a" stroke-width="2"/>')
    g.append(f'<circle cx="{lcd_cx}" cy="{lcd_cy}" r="126" fill="#1d4ed8" stroke="#1e3a8a" stroke-width="2.2"/>')
    g.append(f'<circle cx="{lcd_cx}" cy="{lcd_cy}" r="108" fill="#0f172a" stroke="#334155" stroke-width="3"/>')
    g.append(f'<circle cx="{lcd_cx}" cy="{lcd_cy}" r="88" fill="none" stroke="#10b981" stroke-width="8" stroke-dasharray="14,6"/>')
    g.append(f'<text x="{lcd_cx}" y="{lcd_cy-10}" font-size="18" font-weight="900" fill="#ffffff" text-anchor="middle">GC9A01</text>')
    g.append(f'<text x="{lcd_cx}" y="{lcd_cy+14}" font-size="12.5" font-weight="700" fill="#34d399" text-anchor="middle">7핀 원형 LCD</text>')
    g.append(f'<text x="{lcd_cx}" y="{lcd_cy+36}" font-size="10.5" font-weight="600" fill="#94a3b8" text-anchor="middle">240×240 SPI · 3.3V</text>')

    # 7-pin header on left edge of LCD (Top -> Bottom: RST, CS, DC, SDA, SCL, GND, VCC)
    lcd_pin_pos = {}
    hdr_x = lcd_cx - 134
    hdr_y0 = lcd_cy - 84
    hdr_dy = 28.0
    for idx, (pname, _, col) in enumerate(LCD_PINS):
        py = hdr_y0 + idx * hdr_dy
        g.append(f'<circle cx="{hdr_x}" cy="{py}" r="5.5" fill="#f8fafc" stroke="{col}" stroke-width="2.3"/>')
        g.append(f'<text x="{hdr_x+12}" y="{py+3.8}" font-size="11.5" font-weight="900" fill="#ffffff">{pname}</text>')
        lcd_pin_pos[pname] = (hdr_x - 6, py)

    # ── CLEAN JUMPER WIRES (7 wires total!) ──
    def route_wire(pts, col, label_txt=None, lx=None, ly=None):
        s = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        g.append(f'<polyline points="{s}" fill="none" stroke="#ffffff" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round" opacity="0.88"/>')
        g.append(f'<polyline points="{s}" fill="none" stroke="{col}" stroke-width="3.3" stroke-linecap="round" stroke-linejoin="round"/>')
        g.append(f'<circle cx="{pts[0][0]:.1f}" cy="{pts[0][1]:.1f}" r="4.6" fill="{col}" stroke="#fff" stroke-width="1.2"/>')
        g.append(f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="4.6" fill="{col}" stroke="#fff" stroke-width="1.2"/>')
        if label_txt and lx is not None and ly is not None:
            tw = len(label_txt) * 7.2 + 16
            g.append(f'<rect x="{lx - tw/2:.1f}" y="{ly - 10:.1f}" width="{tw:.1f}" height="20" rx="6" fill="#ffffff" stroke="{col}" stroke-width="1.4"/>')
            g.append(f'<text x="{lx:.1f}" y="{ly+3.8:.1f}" font-size="10.2" font-weight="900" fill="{col}" text-anchor="middle">{label_txt}</text>')

    # 1) 6 Left-bottom wires (5, 18, 23, 19, 22, 3V) -> neatly under bottom -> up to LCD pins
    left_routes = [
        ("22", "RST", "#7c3aed", 4, "22 → RST"),
        ("19", "CS",  "#0f766e", 3, "19 → CS"),
        ("5",  "DC",  "#4338ca", 0, "5 → DC"),
        ("23", "SDA", "#1d4ed8", 2, "23 → SDA"),
        ("18", "SCL", "#0369a1", 1, "18 → SCL"),
        ("3V", "VCC", "#dc2626", 5, "3V → VCC"),
    ]
    for mcu_p, lcd_p, col, k, tag in left_routes:
        mx, my = left_pin_pos[mcu_p]
        tx, ty = lcd_pin_pos[lcd_p]
        lx_lane = bb_x + 62 + k * 9.5
        bot_y = bb_y + bb_h + 16 + k * 14
        mid_x = 528 + k * 28
        route_wire([(mx, my), (lx_lane, my), (lx_lane, bot_y), (mid_x, bot_y), (mid_x, ty), (tx, ty)], col, tag, 742, ty)

    # 2) GND: Right-top G -> cleanly down corridor X=694 -> LCD GND
    gx, gy = right_pin_pos["G"]
    lgx, lgy = lcd_pin_pos["GND"]
    route_wire([(gx, gy), (694, gy), (694, lgy), (lgx, lgy)], "#0f172a", "G → GND", 742, lgy)

    # ── BOTTOM RIGHT: 1:1 Wiring Table (Exact Top-to-Bottom LCD Pin Order!) ──
    tx0, ty0 = 785, 456
    g.append(f'<rect x="{tx0}" y="{ty0}" width="415" height="316" rx="12" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.8"/>')
    g.append(f'<text x="{tx0+18}" y="{ty0+28}" font-size="14.5" font-weight="900" fill="#0f172a">LCD 위→아래 순서대로 1:1 연결 (총 7가닥)</text>')
    for i, (lp, mp, col) in enumerate(LCD_PINS):
        ry = ty0 + 56 + i * 30
        g.append(f'<circle cx="{tx0+28}" cy="{ry-4}" r="6" fill="{col}"/>')
        g.append(f'<text x="{tx0+44}" y="{ry}" font-size="13" font-weight="900" fill="#0f172a">{i+1}. LCD {lp}</text>')
        g.append(f'<text x="{tx0+156}" y="{ry}" font-size="12" font-weight="700" fill="#64748b">────▶</text>')
        g.append(f'<text x="{tx0+214}" y="{ry}" font-size="13" font-weight="900" fill="{col}">LoLin32 {mp}</text>')

    g.append(f'<rect x="{tx0+16}" y="{ty0+262}" width="383" height="40" rx="8" fill="#fef2f2" stroke="#fca5a5" stroke-width="1.2"/>')
    g.append(f'<text x="{tx0+28}" y="{ty0+286}" font-size="11.5" font-weight="900" fill="#b91c1c">⚠ 7번 VCC는 반드시 3V(+3.3V)에만 연결! (5V 금지)</text>')

    # Bottom-left quick note
    g.append('<rect x="44" y="724" width="712" height="48" rx="10" fill="#eff6ff" stroke="#93c5fd" stroke-width="1.5"/>')
    g.append('<text x="64" y="753" font-size="12" font-weight="800" fill="#1e40af">💡 7핀 모듈은 BLK(백라이트) 핀이 따로 없어 VCC(3V)와 GND(G)만 꽂으면 백라이트가 자동 켜집니다!</text>')

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<defs><style>text {{ font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }}</style></defs>
<rect width="{W}" height="{H}" fill="#f8fafc"/>
{"".join(g)}
</svg>'''

    svg_path = OUT_DIR / "13_lcd_breadboard.svg"
    svg_path.write_text(svg, encoding="utf-8")
    print("WROTE:", svg_path)


if __name__ == "__main__":
    main()
