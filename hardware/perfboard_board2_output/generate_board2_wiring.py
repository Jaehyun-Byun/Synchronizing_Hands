"""
Synchronizing Hands — Board 2: Auxiliary Output Perfboard (10 x 24, Cols 1..10, Rows A..X)
=========================================================================================
Dedicated board for:
  - Top Half (Rows E..M):    GC9A01 Circular SPI LCD (8 wires, 1-row spaced)
  - Bottom Half (Rows Q..W): ERM Vibration Motor Low-Side MOSFET Driver (AO3400A, 1N5819, 100Ω, 10kΩ, 100nF)
  - Left Edge (Col 1):       8-wire umbilical link from Board 1 (LoLin32 Lite)

Anti-Short Moats:
  - Col 9 = 100% EMPTY insulation moat between Col 8 (-GND) and Col 10 (+3.3V)
  - Row B = 100% EMPTY insulation moat between Row A (+3.3V) and Row C (-GND)
  - Rows N, O, P = Clean separation zone between LCD (top) and Motor Driver (bottom)

Generates:
  - 01_board2_lcd_motor_front.svg / .png
  - 02_board2_lcd_motor_back_mirrored.svg / .png
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Set, Tuple

COLS = 10
ROWS = 24  # A..X
ROW_NAMES = [chr(ord("A") + i) for i in range(ROWS)]  # A..X


def parse_pad(pad: str) -> Tuple[int, int]:
    r = ord(pad[0].upper()) - ord("A")
    c = int(pad[1:])
    assert 0 <= r < ROWS and 1 <= c <= COLS, f"Pad out of 10x24 bounds: {pad}"
    return r, c


def fmt_pad(r: int, c: int) -> str:
    return f"{ROW_NAMES[r]}{c}"


@dataclass
class Part:
    ref: str
    name: str
    value: str
    pins: Dict[str, Tuple[str, str]]  # label -> (pad, net)


PARTS: List[Part] = [
    Part("R_G",  "Gate Series Resistor",    "100Ω 1/4W",     {"1(PWM)": ("Q1", "PWM_17"), "2(Gate)": ("Q4", "MOT_GATE")}),
    Part("R_PD", "Gate Pull-Down Resistor", "10kΩ 1/4W",     {"1(Gate)": ("R4", "MOT_GATE"), "2(-GND)": ("R8", "GND")}),
    Part("Q1",   "AO3400A (SOT-23->DIP3)",  "AO3400A",       {"G": ("S4", "MOT_GATE"), "S": ("T4", "GND"), "D": ("U4", "MOT_DRAIN")}),
    Part("D1",   "Flyback Schottky Diode",  "1N5819 DO-41",  {"A(Drain)": ("V6", "MOT_DRAIN"), "K(+3.3V)": ("V10", "3V3")}),
    Part("C1",   "Motor EMI Cap",           "100nF (104)",   {"1(Drain)": ("W7", "MOT_DRAIN"), "2(+3.3V)": ("W10", "3V3")}),
]


@dataclass
class Wire:
    net: str
    pads: List[str]
    joints: List[str]
    color: str
    desc: str
    bridge: bool = False


WIRES: List[Wire] = [
    # Power Rails (Col 10 = +3.3V | Col 9 = EMPTY MOAT | Col 8 = -GND; Row B = EMPTY MOAT)
    Wire("3V3", ["A1", "A10"], ["A1", "A10"], "3V3", "Board 1 +3.3V (A1) -> Right +3.3V rail (A10)"),
    Wire("3V3", ["A10", "E10", "I10", "U10", "V10", "W10"],
         ["A10", "E10", "I10", "U10", "V10", "W10"], "3V3", "Right +3.3V rail (Col 10)"),

    Wire("GND", ["C1", "C8"], ["C1", "C8"], "GND", "Board 1 -GND (C1) -> Right -GND rail (C8)"),
    Wire("GND", ["C8", "G8", "R8", "T8"], ["C8", "G8", "R8", "T8"], "GND", "Right -GND rail (Col 8)"),

    # Top Half: GC9A01 SPI LCD Signals (1-row spaced: E, G, I, K, M)
    Wire("LCD_DC",  ["E1", "E4"], ["E1", "E4"], "LCD_DC",  "LCD DC (from Board 1 GPIO5)"),
    Wire("LCD_SCL", ["G1", "G4"], ["G1", "G4"], "LCD_SCL", "LCD SCL/CLK (from Board 1 GPIO18)"),
    Wire("LCD_SDA", ["I1", "I4"], ["I1", "I4"], "LCD_SDA", "LCD SDA/MOSI (from Board 1 GPIO23)"),
    Wire("LCD_CS",  ["K1", "K4"], ["K1", "K4"], "LCD_CS",  "LCD CS (from Board 1 GPIO19)"),
    Wire("LCD_RST", ["M1", "M4"], ["M1", "M4"], "LCD_RST", "LCD RST (from Board 1 GPIO22)"),

    # Bottom Half: Vibration Motor Driver Bridges
    Wire("MOT_GATE",  ["Q4", "R4", "S4"], ["Q4", "R4", "S4"], "GATE", "MOSFET Gate node (Q4-R4-S4)", True),
    Wire("GND",       ["T4", "T5", "T6", "T7", "T8"], ["T4", "T8"], "GND", "Q1 Source (T4) -> -GND rail (T8)"),
    Wire("MOT_DRAIN", ["U4", "U5", "U6", "V6", "W6", "W7"], ["U4", "U6", "V6", "W7"], "DRAIN",
         "Motor Drain node: Q1 D(U4) - MOT-(U6) - D1 A(V6) - C1(W7)", True),
]

COLORS = {
    "3V3": "#dc2626", "GND": "#1e293b", "LCD_DC": "#4338ca", "LCD_SCL": "#0369a1",
    "LCD_SDA": "#1d4ed8", "LCD_CS": "#0f766e", "LCD_RST": "#6d28d9",
    "PWM": "#d97706", "GATE": "#7c3aed", "DRAIN": "#059669",
}


def run_erc() -> Tuple[Dict[str, str], Dict[str, Set[str]]]:
    pad_net: Dict[str, str] = {}
    net_pads: Dict[str, Set[str]] = {}
    lead_cnt: Dict[str, List[str]] = {}

    def claim(pad: str, net: str, src: str, is_lead: bool = False) -> None:
        parse_pad(pad)
        if pad in pad_net and pad_net[pad] != net:
            raise AssertionError(f"BOARD 2 ERC SHORT at {pad}: {pad_net[pad]} vs {net} ({src})")
        pad_net[pad] = net
        net_pads.setdefault(net, set()).add(pad)
        if is_lead:
            lead_cnt.setdefault(pad, []).append(src)

    for p in PARTS:
        for pl, (pad, net) in p.pins.items():
            claim(pad, net, f"{p.ref}:{pl}", True)
    for w in WIRES:
        for p in w.pads:
            parse_pad(p)
        for j in w.joints:
            claim(j, w.net, f"Wire:{w.desc}", False)

    # Check 1 lead per hole
    bad = {k: v for k, v in lead_cnt.items() if len(v) > 1}
    assert not bad, f"Multi-lead hole conflict: {bad}"
    # Check empty moats (Col 9 & Row B)
    for r in range(ROWS):
        assert fmt_pad(r, 9) not in pad_net, f"Col 9 moat violated at {fmt_pad(r, 9)}"
    for c in range(1, COLS + 1):
        assert fmt_pad(1, c) not in pad_net, f"Row B moat violated at {fmt_pad(1, c)}"
    assert net_pads["3V3"].isdisjoint(net_pads["GND"])
    return pad_net, net_pads


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render_board2(mirrored: bool, out_path: Path) -> None:
    W, H = 1480, 1180
    CELL = 34.0
    BX0, BY0 = 560.0, 150.0
    BW, BH = (COLS - 1) * CELL, (ROWS - 1) * CELL
    PM = 28.0

    def xy(pad: str) -> Tuple[float, float]:
        r, c = parse_pad(pad)
        vc = (COLS + 1 - c) if mirrored else c
        return BX0 + (vc - 1) * CELL, BY0 + r * CELL

    out: List[str] = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">']
    out.append("""<defs><style>
      text { font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }
      .h1 { font-size: 24px; font-weight: 800; fill: #0f172a; }
      .h2 { font-size: 12.5px; font-weight: 700; fill: #475569; }
      .coord { font-size: 11px; font-weight: 800; fill: #475569; text-anchor: middle; dominant-baseline: central; }
      .bt { font-size: 13px; font-weight: 900; }
      .bl { font-size: 11.5px; font-weight: 700; fill: #1e293b; dominant-baseline: central; }
      .bs { font-size: 10.5px; font-weight: 600; fill: #64748b; }
    </style></defs>""")
    out.append(f'<rect width="{W}" height="{H}" fill="#f8fafc"/>')

    vlbl = "SOLDER-SIDE VIEW (MIRRORED: 10열 좌 → 1열 우)" if mirrored else "COMPONENT-SIDE VIEW (FRONT · 1열 좌 → 10열 우)"
    out.append('<text x="36" y="42" class="h1">BOARD 2 (출력 전용 보조기판) — GC9A01 LCD + 진동모터 (10 × 24, A~X)</text>')
    out.append(f'<text x="36" y="64" class="h2">{vlbl} · 9열 &amp; B행 빈칸(누선 방지) · Board 1에서 8가닥 연결</text>')

    # Legend
    out.append('<circle cx="44" cy="92" r="7.5" fill="#dc2626"/><text x="44" y="96" font-size="10" font-weight="900" fill="#fff" text-anchor="middle">+</text>')
    out.append('<text x="58" y="96" font-size="11.5" font-weight="800" fill="#dc2626">+3.3V (10열)</text>')
    out.append('<circle cx="165" cy="92" r="7.5" fill="#1e293b"/><text x="165" y="96" font-size="10" font-weight="900" fill="#fff" text-anchor="middle">−</text>')
    out.append('<text x="179" y="96" font-size="11.5" font-weight="800" fill="#1e293b">−GND (8열)</text>')
    out.append('<rect x="275" y="83" width="16" height="16" rx="3" fill="#fef9c3" stroke="#eab308"/>')
    out.append('<text x="298" y="96" font-size="11.5" font-weight="800" fill="#854d0e">노란 띠 = 누선 방지 빈 구멍 (9열 · B행)</text>')

    # Perfboard substrate (10 x 24)
    bx, by, bw, bh = BX0 - PM, BY0 - PM, BW + 2 * PM, BH + 2 * PM
    out.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="14" '
               f'fill="{"#dfc596" if mirrored else "#e6cfa4"}" stroke="#b89862" stroke-width="2.2"/>')

    # Yellow moats: Col 9 & Row B
    m9x, _ = xy("A9")
    out.append(f'<rect x="{m9x-13:.1f}" y="{BY0-14:.1f}" width="26" height="{BH+28:.1f}" rx="7" fill="#fef08a" fill-opacity="0.45"/>')
    _, mby = xy("B1")
    out.append(f'<rect x="{BX0-14:.1f}" y="{mby-13:.1f}" width="{BW+28:.1f}" height="26" rx="7" fill="#fef08a" fill-opacity="0.45"/>')

    # Zone dividers (Top: LCD, Bottom: Motor)
    _, e_y = xy("E1"); _, m_y = xy("M1"); _, q_y = xy("Q1"); _, w_y = xy("W1")
    out.append(f'<rect x="{BX0-16:.1f}" y="{e_y-18:.1f}" width="{BW+32:.1f}" height="{m_y-e_y+36:.1f}" rx="10" fill="rgba(239,246,255,0.28)" stroke="#3b82f6" stroke-width="1.4" stroke-dasharray="5,4"/>')
    out.append(f'<rect x="{BX0-16:.1f}" y="{q_y-18:.1f}" width="{BW+32:.1f}" height="{w_y-q_y+36:.1f}" rx="10" fill="rgba(255,251,235,0.34)" stroke="#d97706" stroke-width="1.4" stroke-dasharray="5,4"/>')

    # Coords 1..10 & A..X
    for c in range(1, COLS + 1):
        vc = (COLS + 1 - c) if mirrored else c
        x = BX0 + (vc - 1) * CELL
        out.append(f'<text x="{x:.1f}" y="{by-12:.1f}" class="coord">{c}</text>')
        out.append(f'<text x="{x:.1f}" y="{by+bh+14:.1f}" class="coord">{c}</text>')
    for r in range(ROWS):
        y = BY0 + r * CELL
        out.append(f'<text x="{bx-14:.1f}" y="{y:.1f}" class="coord">{ROW_NAMES[r]}</text>')
        out.append(f'<text x="{bx+bw+14:.1f}" y="{y:.1f}" class="coord">{ROW_NAMES[r]}</text>')

    # All 240 pads (10 x 24)
    for r in range(ROWS):
        for c in range(1, COLS + 1):
            px, py = xy(fmt_pad(r, c))
            out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="7.2" fill="#c9a56b" stroke="#9e7b43" stroke-width="0.9"/>')
            out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.1" fill="#7a5e34"/>')

    # Wires
    for w in WIRES:
        col = COLORS[w.color]
        lw = 4.2 if w.bridge else 3.0
        pts = " ".join(f"{xy(p)[0]:.1f},{xy(p)[1]:.1f}" for p in w.pads)
        out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="{lw}" stroke-linecap="round" stroke-linejoin="round"/>')
        for jp in w.joints:
            jx, jy = xy(jp)
            out.append(f'<circle cx="{jx:.1f}" cy="{jy:.1f}" r="4.8" fill="{col}"/>')

    # Components (R_G 100Ω, R_PD 10kΩ, Q1 AO3400A, D1 1N5819, C1 100nF)
    def draw_res(p1: str, p2: str, lbl: str, bands: Tuple[str, str, str, str]) -> None:
        x1, y1 = xy(p1); x2, y2 = xy(p2); mx = (x1 + x2) / 2
        out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#64748b" stroke-width="2.6"/>')
        out.append(f'<rect x="{mx-26:.1f}" y="{y1-9:.1f}" width="52" height="18" rx="5" fill="#f3d5a5" stroke="#7c5a2b" stroke-width="1.5"/>')
        for i, bc in enumerate(bands):
            out.append(f'<rect x="{mx-16+i*10:.1f}" y="{y1-8:.1f}" width="4.5" height="16" fill="{bc}"/>')
        out.append(f'<text x="{mx:.1f}" y="{y1-14:.1f}" font-size="9.5" font-weight="900" fill="#1e293b" text-anchor="middle">{lbl}</text>')

    draw_res("Q1", "Q4", "100Ω (R_G)", ("#78350f", "#111827", "#78350f", "#ca8a04"))
    draw_res("R4", "R8", "10kΩ (R_PD)", ("#78350f", "#111827", "#ea580c", "#ca8a04"))

    # Q1 AO3400A (S4=G, T4=S, U4=D)
    qgx, qgy = xy("S4"); qsx, qsy = xy("T4"); qdx, qdy = xy("U4")
    out.append(f'<rect x="{qgx-14:.1f}" y="{qgy-12:.1f}" width="28" height="{qdy-qgy+24:.1f}" rx="6" fill="#0f766e" stroke="#134e4a" stroke-width="1.8"/>')
    for l, (px, py) in [("G", (qgx, qgy)), ("S", (qsx, qsy)), ("D", (qdx, qdy))]:
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6.8" fill="#fff" stroke="#134e4a" stroke-width="1.4"/>')
        out.append(f'<text x="{px:.1f}" y="{py+0.5:.1f}" font-size="9.5" font-weight="900" fill="#0f172a" text-anchor="middle" dominant-baseline="central">{l}</text>')
    qlx = qgx + (22 if mirrored else -22)
    out.append(f'<text x="{qlx:.1f}" y="{qsy:.1f}" font-size="9.5" font-weight="900" fill="#0f766e" text-anchor="{"start" if mirrored else "end"}" dominant-baseline="central">AO3400A</text>')

    # D1 1N5819 (V6=A, V10=K silver band!)
    d1x, d1y = xy("V6"); d2x, d2y = xy("V10"); dmx = (d1x + d2x) / 2
    out.append(f'<line x1="{d1x:.1f}" y1="{d1y:.1f}" x2="{d2x:.1f}" y2="{d2y:.1f}" stroke="#64748b" stroke-width="2.6"/>')
    out.append(f'<rect x="{dmx-26:.1f}" y="{d1y-9:.1f}" width="52" height="18" rx="4" fill="#1e293b"/>')
    bx_k = dmx - 20 if mirrored else dmx + 14
    out.append(f'<rect x="{bx_k:.1f}" y="{d1y-8:.1f}" width="6.5" height="16" fill="#e2e8f0"/>')
    out.append(f'<text x="{dmx:.1f}" y="{d1y-13:.1f}" font-size="9.5" font-weight="900" fill="#1e293b" text-anchor="middle">1N5819 (은색띠→V10)</text>')

    # C1 100nF (W7 <-> W10)
    c1x, c1y = xy("W7"); c2x, c2y = xy("W10"); cmx = (c1x + c2x) / 2
    out.append(f'<line x1="{c1x:.1f}" y1="{c1y:.1f}" x2="{c2x:.1f}" y2="{c2y:.1f}" stroke="#64748b" stroke-width="2.4"/>')
    out.append(f'<ellipse cx="{cmx:.1f}" cy="{c1y:.1f}" rx="15" ry="9" fill="#f59e0b" stroke="#92400e" stroke-width="1.5"/>')
    out.append(f'<text x="{cmx:.1f}" y="{c1y+0.5:.1f}" font-size="9" font-weight="900" fill="#1e293b" text-anchor="middle" dominant-baseline="central">104</text>')

    # Polarity badges
    def badge(pad: str, sym: str, bg: str) -> None:
        px, py = xy(pad)
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="7.5" fill="{bg}" stroke="#fff" stroke-width="1.4"/>')
        out.append(f'<text x="{px:.1f}" y="{py+0.5:.1f}" font-size="9.5" font-weight="900" fill="#fff" text-anchor="middle" dominant-baseline="central">{sym}</text>')

    badge("A1", "+", "#dc2626"); badge("C1", "−", "#1e293b")
    badge("E10", "+", "#dc2626"); badge("G8", "−", "#1e293b"); badge("I10", "+", "#dc2626")
    badge("U10", "+", "#dc2626"); badge("U6", "−", "#059669")
    badge("V10", "+", "#dc2626"); badge("W10", "+", "#dc2626")

    # External Boxes (Left: Board 1 8-wire umbilical | Right: GC9A01 LCD + ERM Motor)
    def sbox(orig_left: bool) -> Tuple[float, float]:
        is_l = (not orig_left) if mirrored else orig_left
        return (36.0, 446.0) if is_l else (1034.0, 1034.0)

    lx, la = sbox(True)
    rx, ra = sbox(False)
    sgn_l = -1 if mirrored else 1
    sgn_r = 1 if mirrored else -1
    tx_l = lx + (16 if mirrored else 394); an_l = "start" if mirrored else "end"
    tx_r = rx + (394 if mirrored else 16); an_r = "end" if mirrored else "start"

    def ext_wire(ax: float, ay: float, pad: str, col: str, off: float) -> None:
        px, py = xy(pad)
        bx_w = ax + off
        out.append(f'<polyline points="{ax:.1f},{ay:.1f} {bx_w:.1f},{ay:.1f} {bx_w:.1f},{py:.1f} {px:.1f},{py:.1f}" '
                   f'fill="none" stroke="{col}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>')

    # LEFT BOX: From Board 1 (8 wires)
    out.append(f'<rect x="{lx:.1f}" y="102" width="410" height="652" rx="12" fill="#ffffff" stroke="#64748b" stroke-width="1.8"/>')
    out.append(f'<text x="{lx+18:.1f}" y="126" class="bt" fill="#0f172a">BOARD 1 (LoLin32 Lite)에서 오는 8가닥</text>')
    b1_wires = [
        ("[+] +3.3V (Board1 3V/Col1) → A1",  "A1", COLORS["3V3"]),
        ("[−] −GND  (Board1 G/Col3)  → C1",  "C1", COLORS["GND"]),
        ("LCD DC    (Board1 GPIO5)   → E1",  "E1", COLORS["LCD_DC"]),
        ("LCD SCL   (Board1 GPIO18)  → G1",  "G1", COLORS["LCD_SCL"]),
        ("LCD SDA   (Board1 GPIO23)  → I1",  "I1", COLORS["LCD_SDA"]),
        ("LCD CS    (Board1 GPIO19)  → K1",  "K1", COLORS["LCD_CS"]),
        ("LCD RST   (Board1 GPIO22)  → M1",  "M1", COLORS["LCD_RST"]),
        ("Motor PWM (Board1 GPIO17)  → Q1",  "Q1", COLORS["PWM"]),
    ]
    for lbl, pad, col in b1_wires:
        _, py = xy(pad)
        out.append(f'<text x="{tx_l:.1f}" y="{py:.1f}" class="bl" text-anchor="{an_l}">{lbl}</text>')
        ext_wire(la, py, pad, col, sgn_l * 22)

    # RIGHT TOP BOX: GC9A01 Circular SPI LCD
    out.append(f'<rect x="{rx:.1f}" y="220" width="410" height="390" rx="12" fill="#eff6ff" stroke="#2563eb" stroke-width="1.8"/>')
    out.append(f'<text x="{rx+18:.1f}" y="246" class="bt" fill="#1d4ed8">GC9A01 원형 SPI LCD (상단 구역)</text>')
    lcd_c = rx + (80 if mirrored else 326)
    out.append(f'<circle cx="{lcd_c:.1f}" cy="415" r="58" fill="#dbeafe" stroke="#2563eb" stroke-width="2.2"/>')
    out.append(f'<text x="{lcd_c:.1f}" y="411" font-size="14" font-weight="900" fill="#1e3a8a" text-anchor="middle">GC9A01</text>')
    out.append(f'<text x="{lcd_c:.1f}" y="429" font-size="10.5" font-weight="700" fill="#1d4ed8" text-anchor="middle">1.28" LCD</text>')
    for lbl, pad, col, ly, off in [
        ("[+] VCC → E10 (+3.3V)",    "E10", COLORS["3V3"],     280, 16),
        ("[−] GND → G8 (−GND)",      "G8",  COLORS["GND"],     312, 26),
        ("[+] BL* → I10 (3.3V확인)", "I10", COLORS["3V3"],     344, 36),
        ("DC  → E4  (GPIO5)",        "E4",  COLORS["LCD_DC"],  400, 46),
        ("SCL → G4  (GPIO18)",       "G4",  COLORS["LCD_SCL"], 434, 56),
        ("SDA → I4  (GPIO23)",       "I4",  COLORS["LCD_SDA"], 468, 66),
        ("CS  → K4  (GPIO19)",       "K4",  COLORS["LCD_CS"],  502, 76),
        ("RST → M4  (GPIO22)",       "M4",  COLORS["LCD_RST"], 536, 86),
    ]:
        out.append(f'<text x="{tx_r:.1f}" y="{ly}" class="bl" text-anchor="{an_r}">{lbl}</text>')
        ext_wire(ra, ly, pad, col, sgn_r * off)

    # RIGHT BOTTOM BOX: ERM Vibration Motor
    out.append(f'<rect x="{rx:.1f}" y="680" width="410" height="230" rx="12" fill="#fffbeb" stroke="#d97706" stroke-width="1.8"/>')
    out.append(f'<text x="{rx+18:.1f}" y="708" class="bt" fill="#b45309">ERM 진동모터 3V (하단 구역 Q~W행)</text>')
    mcx = rx + (80 if mirrored else 330)
    out.append(f'<circle cx="{mcx:.1f}" cy="795" r="36" fill="#fde68a" stroke="#b45309" stroke-width="2.4"/>')
    out.append(f'<text x="{mcx:.1f}" y="801" font-size="18" font-weight="900" fill="#78350f" text-anchor="middle">M</text>')
    _, u_y = xy("U10")
    out.append(f'<text x="{tx_r:.1f}" y="{u_y-16:.1f}" class="bl" text-anchor="{an_r}">[+] 빨간선 → U10 (+3.3V)</text>')
    out.append(f'<text x="{tx_r:.1f}" y="{u_y+18:.1f}" class="bl" text-anchor="{an_r}">[−] 검은선 → U6 (Q1 Drain)</text>')
    ext_wire(ra, u_y - 16, "U10", COLORS["3V3"],   sgn_r * 20)
    ext_wire(ra, u_y + 18, "U6",  COLORS["DRAIN"], sgn_r * 36)
    out.append(f'<text x="{rx+18:.1f}" y="870" class="bs">• Q1(S4=G, T4=S→GND, U4=D) — 변환기판 G/D/S 실측 필수!</text>')
    out.append(f'<text x="{rx+18:.1f}" y="892" class="bs">• 1N5819 은색띠(K)는 반드시 V10(+3.3V) 방향!</text>')

    # Bottom Engineering Summary
    out.append('<rect x="36" y="1008" width="1408" height="142" rx="12" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.6"/>')
    out.append('<text x="58" y="1038" class="bt" fill="#0f172a">BOARD 2 (10 × 24, A~X) 조립 체크리스트</text>')
    out.append('<text x="58" y="1068" font-size="12.5" font-weight="700" fill="#1e293b">1. 전원 분리: Col 10(+3.3V 빨강) · Col 9(노란 빈칸) · Col 8(−GND 검정) · Row B(노란 빈칸) → 쇼트 위험 0!</text>')
    out.append('<text x="58" y="1096" font-size="12.5" font-weight="700" fill="#1e293b">2. 상단 LCD(E~M행): 5개 SPI 신호선 모두 1줄씩 띄움(E,G,I,K,M) · 전원은 E10(+), G8(−), I10(BL* 3.3V 확인후).</text>')
    out.append('<text x="58" y="1124" font-size="12.5" font-weight="700" fill="#1e293b">3. 하단 진동모터(Q~W행): 100Ω(Q1↔Q4) · 10kΩ(R4↔R8) · AO3400A(S4=G, T4=S, U4=D) · 1N5819(V6↔V10) · 100nF(W7↔W10) · 모터(U10+, U6−).</text>')

    out.append('</svg>')
    out_path.write_text("\n".join(out), encoding="utf-8")


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    pad_net, net_pads = run_erc()
    print(f"BOARD 2 (10x24) ERC PASSED: {len(pad_net)} pads | {len(net_pads)} nets | Col 9 & Row B moats 100% empty!")
    render_board2(False, out_dir / "01_board2_lcd_motor_front.svg")
    render_board2(True,  out_dir / "02_board2_lcd_motor_back_mirrored.svg")
    (out_dir / "board2_verified.json").write_text(
        json.dumps({"board": "Board 2 Output (10x24, A..X)", "used_pads": len(pad_net),
                    "nets": {k: sorted(v) for k, v in sorted(net_pads.items())}},
                   ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("WROTE BOARD 2 FRONT & BACK SVGs!")


if __name__ == "__main__":
    main()
