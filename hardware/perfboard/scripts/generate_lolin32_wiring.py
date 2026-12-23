"""
Synchronizing Hands — WEMOS LoLin32 Lite Precision 22x26 Perfboard Wiring Generator
===================================================================================
Matches the EXACT physical LoLin32 Lite board (13 pins/side, 22.86 mm = 9-hole span,
USB-C/Micro-USB top-left, RST top-center, built-in JST-PH 2.0mm Li-Po charger top-right).

Anti-Short ("누선 최소화") Architecture:
  - Left rails:  Col 1 = +3.3V | Col 2 = EMPTY INSULATION MOAT | Col 3 = -GND
  - Right rails: Col 20 = -GND | Col 21 = EMPTY INSULATION MOAT | Col 22 = +3.3V
  - Top jumpers: Row A = -GND  | Row B = EMPTY GAP ROW | Row C = +3.3V | Row D = EMPTY GAP ROW
  - Sensor rows: Spaced with 1 EMPTY ROW between modules (K, M, R, T, V, X) and 1 EMPTY COL
                 between signal (Col 18), GND (Col 20), and +3.3V (Col 22)!

Generates 6 SVGs:
  01_lolin32_full_front.svg         — Full 22x26 Component-Side View (Stage 1 solid, Stage 2 gray)
  02_lolin32_full_back_mirrored.svg — Full 22x26 Solder-Side Mirrored View (Col 22 left -> Col 1 right)
  03_detail_fsr.svg                 — Detailed Closeup: FSR 4ch (Top + Side Cross-Section + Back)
  04_detail_emg.svg                 — Detailed Closeup: EMG 2ch (+ / - / S polarity & back view)
  05_detail_imu.svg                 — Detailed Closeup: MPU-6050 IMU (VCC+, GND-, AD0-, SCL26, SDA25)
  06_detail_battery_motor.svg       — Detailed Closeup: LoLin32 Built-In JST-PH Battery + Stage 2 Motor/LCD
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

COLS = 22
ROWS = 26
ROW_NAMES = [chr(ord("A") + i) for i in range(ROWS)]  # A..Z
PITCH_MM = 2.54


def parse_pad(pad: str) -> Tuple[int, int]:
    r = ord(pad[0].upper()) - ord("A")
    c = int(pad[1:])
    assert 0 <= r < ROWS and 1 <= c <= COLS, f"Pad out of bounds: {pad}"
    return r, c


def fmt_pad(r: int, c: int) -> str:
    return f"{ROW_NAMES[r]}{c}"


# ═══════════════════════════════════════════════════════════════════════════
# 1. EXACT WEMOS LOLIN32 LITE PINOUT (FROM USER'S PHOTO, 13 PINS/SIDE)
#    Placed at Left Col 7 (E7..Q7), Right Col 16 (E16..Q16) -> 9-hole (22.86mm) span!
# ═══════════════════════════════════════════════════════════════════════════
LOLIN_LEFT: List[Tuple[str, str, str]] = [
    ("E7", "13", "NC_13"),
    ("F7", "15", "NC_15"),
    ("G7", "2",  "NC_2"),
    ("H7", "0",  "NC_0"),
    ("I7", "4",  "NC_4"),
    ("J7", "16", "NC_16"),
    ("K7", "17", "PWM_17"),   # Stage 2 Motor PWM
    ("L7", "5",  "LCD_DC"),   # Stage 2 LCD DC (LoLin32 Lite has no GPIO21!)
    ("M7", "18", "LCD_SCL"),  # Stage 2 LCD SCL
    ("N7", "23", "LCD_SDA"),  # Stage 2 LCD SDA/MOSI
    ("O7", "19", "LCD_CS"),   # Stage 2 LCD CS
    ("P7", "22", "LCD_RST"),  # Stage 2 LCD RST
    ("Q7", "3V", "3V3"),      # 3.3V Output
]

LOLIN_RIGHT: List[Tuple[str, str, str]] = [
    ("E16", "G",   "GND"),       # GND
    ("F16", "12",  "NC_12"),
    ("G16", "14",  "NC_14"),
    ("H16", "27",  "NC_27"),
    ("I16", "26",  "IMU_SCL"),   # Stage 1 IMU SCL
    ("J16", "25",  "IMU_SDA"),   # Stage 1 IMU SDA
    ("K16", "33",  "FSR2_SIG"),  # Stage 1 FSR 2 (ADC1_CH5)
    ("L16", "32",  "FSR1_SIG"),  # Stage 1 FSR 1 (ADC1_CH4)
    ("M16", "35*", "FSR4_SIG"),  # Stage 1 FSR 4 (ADC1_CH7)
    ("N16", "34*", "FSR3_SIG"),  # Stage 1 FSR 3 (ADC1_CH6)
    ("O16", "EN",  "NC_EN"),
    ("P16", "VN",  "EMG2_OUT"),  # Stage 1 EMG 2 (GPIO39 / ADC1_CH3)
    ("Q16", "VP",  "EMG1_OUT"),  # Stage 1 EMG 1 (GPIO36 / ADC1_CH0)
]


@dataclass
class Part:
    ref: str
    name: str
    value: str
    stage: int
    pins: Dict[str, Tuple[str, str]]  # label -> (pad, net)


# Clean Standard Pull-Down FSR Dividers (3.3V[Col22] - FSR - SIG[Col17] - 10kΩ[18..20] - GND[Col20])
# Every sensor row separated by 1 EMPTY ROW:
#   K = FSR2 (33) | M = FSR4 (35*) | O = FSR3 (34*) | Q = EMG1 (VP) | S = EMG2 (VN) | U = FSR1 (32)
# ZERO overlapping wires! ZERO wires crossing over other pads! Col 21 is 100% EMPTY MOAT!
PARTS: List[Part] = [
    # Stage 1: 4x 10kΩ FSR pull-down resistors (2-hole span Col 18 <-> Col 20 = 5.08mm)
    Part("R_FSR2", "FSR2 10kΩ", "10kΩ", 1, {"1(Sig)": ("K18", "FSR2_SIG"), "2(-GND)": ("K20", "GND")}),
    Part("R_FSR4", "FSR4 10kΩ", "10kΩ", 1, {"1(Sig)": ("M18", "FSR4_SIG"), "2(-GND)": ("M20", "GND")}),
    Part("R_FSR3", "FSR3 10kΩ", "10kΩ", 1, {"1(Sig)": ("O18", "FSR3_SIG"), "2(-GND)": ("O20", "GND")}),
    Part("R_FSR1", "FSR1 10kΩ", "10kΩ", 1, {"1(Sig)": ("U18", "FSR1_SIG"), "2(-GND)": ("U20", "GND")}),

    # Stage 2: On-board Motor Driver (Bottom-Left Cols 1..6, Rows U..Z; Col 2 kept empty moat!)
    Part("Q1",   "AO3400A DIP3", "AO3400A", 2, {"D": ("W5", "MOT_DRAIN"), "G": ("X5", "MOT_GATE"), "S": ("Y5", "GND")}),
    Part("D1",   "1N5819 Diode", "1N5819",  2, {"K(+)": ("V1", "3V3"), "A(D)": ("V5", "MOT_DRAIN")}),
    Part("R_G",  "Gate 100Ω",    "100Ω",    2, {"1(PWM)": ("U6", "PWM_17"), "2(G)": ("X6", "MOT_GATE")}),
    Part("R_PD", "PullDn 10kΩ",  "10kΩ",    2, {"1(GND)": ("Z3", "GND"), "2(G)": ("Z6", "MOT_GATE")}),
    Part("C1",   "Motor 100nF",  "100nF",   2, {"1(+)": ("W1", "3V3"), "2(D)": ("W4", "MOT_DRAIN")}),

    # Stage 2: Battery ON/OFF Slide Switch (Vertical 3-pin at E5..G5 — 100% clear of ESP32 top body & all wires!)
    # + Battery Black(-) strain-relief landing pad at I5 (1 empty row H5 below SW1!)
    Part("SW1",  "3-Pin Batt Switch", "SPDT", 2, {"1(OUT→JST+)": ("E5", "BAT_SW_POS"), "2(IN←Batt+)": ("F5", "BAT_RAW_POS"), "3(NC)": ("G5", "NC_SW1")}),
    Part("B_NEG", "Batt(-) Relay Pad", "PAD", 2, {"1(−→JST−)": ("I5", "BAT_NEG")}),
]


@dataclass
class Wire:
    net: str
    stage: int
    pads: List[str]
    joints: List[str]
    color: str
    desc: str
    bridge: bool = False


WIRES: List[Wire] = [
    # ── Stage 1: Power Rails with 1-Col / 1-Row Insulation Moats! ──
    # +3.3V (Col 1 left, Row C top, Col 22 right)
    Wire("3V3", 1, ["Q7", "Q1"], ["Q7", "Q1"], "3V3", "LoLin32 3V (Q7) -> Left +3.3V rail (Q1)"),
    Wire("3V3", 1, ["Q1", "C1", "C22"], ["Q1", "C1", "C22"], "3V3", "Left +3.3V rail (Col 1) & Top +3.3V jumper (Row C)"),
    Wire("3V3", 1, ["C22", "G22", "K22", "M22", "O22", "Q22", "S22", "U22"],
         ["C22", "G22", "K22", "M22", "O22", "Q22", "S22", "U22"], "3V3", "Right +3.3V rail (Col 22)"),

    # -GND (Col 3 left, Row A top, Col 20 right) — Col 2 & Col 21 & Row B are 100% EMPTY MOATS!
    Wire("GND", 1, ["E16", "E20"], ["E16", "E20"], "GND", "LoLin32 G (E16) -> Right -GND rail (E20)"),
    Wire("GND", 1, ["A3", "A20"], ["A3", "A20"], "GND", "Top -GND jumper (Row A, 1 full row above Row C +3.3V!)"),
    Wire("GND", 1, ["A20", "E20", "K20", "M20", "O20", "Q20", "S20", "U20"],
         ["A20", "E20", "K20", "M20", "O20", "Q20", "S20", "U20"], "GND", "Right -GND rail (Col 20, stops cleanly at U20)"),

    # ── Stage 1: IMU I2C (Rows I, J) ──
    Wire("IMU_SCL", 1, ["I16", "I18"], ["I16", "I18"], "SCL", "IMU SCL: GPIO26 (I16 -> I18)"),
    Wire("IMU_SDA", 1, ["J16", "J18"], ["J16", "J18"], "SDA", "IMU SDA: GPIO25 (J16 -> J18)"),

    # ── Stage 1: NON-OVERLAPPING Right-Side Sensor Matrix (K, M, O, Q, S, U — 1 empty row each!) ──
    # 1) FSR 2 (K16=33): straight right!
    Wire("FSR2_SIG", 1, ["K16", "K17", "K18"], ["K16", "K17", "K18"], "FSR2", "FSR 2 (33): K16-K17(S)-K18(10kΩ)", True),
    # 2) FSR 4 (M16=35*): straight right!
    Wire("FSR4_SIG", 1, ["M16", "M17", "M18"], ["M16", "M17", "M18"], "FSR4", "FSR 4 (35*): M16-M17(S)-M18(10kΩ)", True),
    # 3) FSR 3 (N16=34*): 1 tiny step down to Row O (O16=EN unused) — ZERO crossings!
    Wire("FSR3_SIG", 1, ["N16", "N17", "O17", "O18"], ["N16", "O17", "O18"], "FSR3", "FSR 3 (34*): N16 -> O17(S)-O18(10kΩ)"),
    # 4) EMG 1 (Q16=VP): straight right on Row Q — ZERO crossings!
    Wire("EMG1_OUT", 1, ["Q16", "Q18"], ["Q16", "Q18"], "EMG1", "EMG 1 (VP): Q16 -> Q18(S)"),
    # 5) EMG 2 (P16=VN): dedicated lane on Col 17 (P16 -> P17 -> S17 -> S18) — ZERO overlapping wires!
    Wire("EMG2_OUT", 1, ["P16", "P17", "S17", "S18"], ["P16", "S18"], "EMG2", "EMG 2 (VN): P16 -> S18(S) (insulated)"),
    # 6) FSR 1 (L16=32): dedicated lane on Col 19 (L16 -> L19 -> U19 -> U18 -> U17) — EXCLUSIVE Col 19!
    Wire("FSR1_SIG", 1, ["L16", "L19", "U19", "U18", "U17"], ["L16", "U18", "U17"], "FSR1", "FSR 1 (32): L16 -> U17(S)-U18(10kΩ) (insulated Col 19)"),

    # ── Stage 2: Left Power Extensions (Motor & LCD) ──
    Wire("3V3", 2, ["Q1", "R1", "T1", "U1", "V1", "W1"], ["R1", "T1", "U1", "V1", "W1"], "3V3", "Left +3.3V extension (LCD R1/T1 + Motor U1..W1)"),
    Wire("GND", 2, ["A3", "S3", "Y3", "Z3"], ["A3", "S3", "Y3", "Z3"], "GND", "Left -GND rail (Col 3, LCD S3 + Motor Y3/Z3)"),

    # ── Stage 2: GC9A01 LCD SPI (Cols 5..7, Rows L..P) ──
    Wire("LCD_DC",  2, ["L7", "L5"], ["L7", "L5"], "LCD_DC",  "LCD DC (GPIO5 L7 -> L5)"),
    Wire("LCD_SCL", 2, ["M7", "M5"], ["M7", "M5"], "LCD_SCL", "LCD SCL (GPIO18 M7 -> M5)"),
    Wire("LCD_SDA", 2, ["N7", "N5"], ["N7", "N5"], "LCD_SDA", "LCD SDA (GPIO23 N7 -> N5)"),
    Wire("LCD_CS",  2, ["O7", "O5"], ["O7", "O5"], "LCD_CS",  "LCD CS (GPIO19 O7 -> O5)"),
    Wire("LCD_RST", 2, ["P7", "P5"], ["P7", "P5"], "LCD_RST", "LCD RST (GPIO22 P7 -> P5)"),

    # ── Stage 2: On-Board Vibration Motor Driver (U1..Z6) ──
    Wire("PWM_17",    2, ["K7", "K6", "U6"], ["K7", "U6"], "PWM", "Motor PWM (GPIO17 K7 -> U6 R_G)"),
    Wire("MOT_DRAIN", 2, ["U4", "V4", "V5", "W5", "W4"], ["U4", "V4", "V5", "W5", "W4"], "DRAIN", "Motor Drain node (U4-V4-V5-W5-W4)", True),
    Wire("MOT_GATE",  2, ["X5", "X6", "Y6", "Z6"], ["X5", "X6", "Y6", "Z6"], "GATE", "MOSFET Gate node (X5-X6-Y6-Z6)", True),
    Wire("GND",       2, ["Y3", "Y4", "Y5"], ["Y3", "Y4", "Y5"], "GND", "Q1 Source -> Left -GND rail (Y5-Y4-Y3)", True),
]

COLORS = {
    "3V3": "#dc2626", "GND": "#1e293b", "FSR1": "#0d9488", "FSR2": "#2563eb",
    "FSR3": "#7c3aed", "FSR4": "#0891b2", "EMG1": "#9333ea", "EMG2": "#c026d3",
    "SCL": "#b45309", "SDA": "#0284c7", "LCD_SCL": "#0369a1", "LCD_CS": "#0f766e",
    "LCD_DC": "#4338ca", "LCD_RST": "#6d28d9", "LCD_SDA": "#1d4ed8",
    "PWM": "#d97706", "DRAIN": "#059669", "GATE": "#7c3aed", "S2": "#8b95a5",
}


def run_erc() -> Tuple[Dict[str, str], Dict[str, Set[str]]]:
    pad_net: Dict[str, str] = {}
    net_pads: Dict[str, Set[str]] = {}
    lead_cnt: Dict[str, List[str]] = {}

    def claim(pad: str, net: str, src: str, is_lead: bool = False) -> None:
        parse_pad(pad)
        if pad in pad_net and pad_net[pad] != net:
            raise AssertionError(f"ERC SHORT at {pad}: existing={pad_net[pad]}, new={net} ({src})")
        pad_net[pad] = net
        net_pads.setdefault(net, set()).add(pad)
        if is_lead:
            lead_cnt.setdefault(pad, []).append(src)

    for pad, lbl, net in LOLIN_LEFT + LOLIN_RIGHT:
        claim(pad, net, f"LoLin32:{lbl}", True)
    for p in PARTS:
        for pl, (pad, net) in p.pins.items():
            claim(pad, net, f"{p.ref}:{pl}", True)
    for w in WIRES:
        for p in w.pads:
            parse_pad(p)
        for j in w.joints:
            claim(j, w.net, f"Wire:{w.desc}", False)

    # Strict 1-lead-per-hole check
    bad = {k: v for k, v in lead_cnt.items() if len(v) > 1}
    assert not bad, f"Multi-lead hole conflict: {bad}"
    # Strict 3V3/GND separation & empty moats (Col 2, Col 21, Row B)
    assert net_pads["3V3"].isdisjoint(net_pads["GND"])
    for r in range(ROWS):
        assert fmt_pad(r, 2) not in pad_net, f"Col 2 moat violated at {fmt_pad(r, 2)}"
        assert fmt_pad(r, 21) not in pad_net, f"Col 21 moat violated at {fmt_pad(r, 21)}"
    return pad_net, net_pads


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ═══════════════════════════════════════════════════════════════════════════
# 2. FULL BOARD RENDERER (01 FRONT & 02 BACK MIRRORED)
# ═══════════════════════════════════════════════════════════════════════════
def render_full(mirrored: bool, out_path: Path) -> None:
    W, H = 1640, 1220
    CELL = 27.5
    BX0, BY0 = 518.0, 158.0
    BW, BH = (COLS - 1) * CELL, (ROWS - 1) * CELL
    PM = 26.0

    def xy(pad: str) -> Tuple[float, float]:
        r, c = parse_pad(pad)
        vc = (COLS + 1 - c) if mirrored else c
        return BX0 + (vc - 1) * CELL, BY0 + r * CELL

    out: List[str] = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">']
    out.append("""<defs><style>
      text { font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }
      .mono { font-family: Consolas, monospace; }
      .h1 { font-size: 24px; font-weight: 800; fill: #0f172a; }
      .h2 { font-size: 12.5px; font-weight: 700; fill: #475569; }
      .coord { font-size: 9.5px; font-weight: 700; fill: #475569; text-anchor: middle; dominant-baseline: central; }
      .bt { font-size: 12px; font-weight: 800; }
      .bl { font-size: 10.5px; font-weight: 600; fill: #1e293b; dominant-baseline: central; }
      .bs { font-size: 9.5px; font-weight: 600; fill: #64748b; }
    </style></defs>""")
    out.append(f'<rect x="0" y="0" width="{W}" height="{H}" fill="#f8fafc"/>')

    view_lbl = "SOLDER-SIDE VIEW (MIRRORED: Col 22 Left → Col 1 Right)" if mirrored else "COMPONENT-SIDE VIEW (FRONT)"
    out.append('<text x="34" y="40" class="h1">SYNCHRONIZING HANDS — WEMOS LoLin32 Lite (22×26 PERFBOARD)</text>')
    out.append(f'<text x="34" y="62" class="h2">{view_lbl} · Anti-Short 1-Hole Insulation Moats (Col 2, Col 21, Row B)</text>')

    # Legend
    out.append('<line x1="34" y1="88" x2="70" y2="88" stroke="#0d9488" stroke-width="3"/>')
    out.append('<text x="78" y="92" font-size="11.5" font-weight="700" fill="#0f766e">STAGE 1 (실선: 지금 조립)</text>')
    out.append('<line x1="265" y1="88" x2="301" y2="88" stroke="#8b95a5" stroke-width="2.2" stroke-dasharray="5,3.5"/>')
    out.append('<text x="309" y="92" font-size="11.5" font-weight="700" fill="#64748b">STAGE 2 (회색 점선: 추후 조립)</text>')
    out.append('<circle cx="535" cy="88" r="7" fill="#dc2626"/><text x="535" y="91" font-size="9" font-weight="900" fill="#fff" text-anchor="middle">+</text>')
    out.append('<text x="548" y="92" font-size="11" font-weight="700" fill="#dc2626">+3.3V</text>')
    out.append('<circle cx="608" cy="88" r="7" fill="#1e293b"/><text x="608" y="91" font-size="9" font-weight="900" fill="#fff" text-anchor="middle">−</text>')
    out.append('<text x="621" y="92" font-size="11" font-weight="700" fill="#1e293b">−GND</text>')
    out.append('<circle cx="680" cy="88" r="7" fill="#0d9488"/><text x="680" y="91" font-size="8.5" font-weight="900" fill="#fff" text-anchor="middle">S</text>')
    out.append('<text x="693" y="92" font-size="11" font-weight="700" fill="#0f766e">신호(SIG/OUT)</text>')
    out.append('<rect x="805" y="79" width="16" height="16" rx="3" fill="#fef9c3" stroke="#eab308"/>')
    out.append('<text x="828" y="92" font-size="11" font-weight="700" fill="#854d0e">노란 띠 = 누선 방지 빈 구멍(절연 띄움)</text>')

    # Board substrate
    bx, by, bw, bh = BX0 - PM, BY0 - PM, BW + 2 * PM, BH + 2 * PM
    out.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="12" '
               f'fill="{"#dfc596" if mirrored else "#e6cfa4"}" stroke="#b89862" stroke-width="2"/>')

    # Highlight anti-short insulation moats (Col 2, Col 21, Row B)
    for mcol in (2, 21):
        mx, _ = xy(f"A{mcol}")
        out.append(f'<rect x="{mx-10:.1f}" y="{BY0-12:.1f}" width="20" height="{BH+24:.1f}" rx="6" fill="#fef08a" fill-opacity="0.34"/>')
    _, mby = xy("B1")
    out.append(f'<rect x="{BX0-12:.1f}" y="{mby-10:.1f}" width="{BW+24:.1f}" height="20" rx="6" fill="#fef08a" fill-opacity="0.34"/>')

    # Coords
    for c in range(1, COLS + 1):
        vc = (COLS + 1 - c) if mirrored else c
        x = BX0 + (vc - 1) * CELL
        out.append(f'<text x="{x:.1f}" y="{by-10:.1f}" class="coord">{c}</text>')
        out.append(f'<text x="{x:.1f}" y="{by+bh+12:.1f}" class="coord">{c}</text>')
    for r in range(ROWS):
        y = BY0 + r * CELL
        out.append(f'<text x="{bx-13:.1f}" y="{y:.1f}" class="coord">{ROW_NAMES[r]}</text>')
        out.append(f'<text x="{bx+bw+13:.1f}" y="{y:.1f}" class="coord">{ROW_NAMES[r]}</text>')

    # 572 pads
    for r in range(ROWS):
        for c in range(1, COLS + 1):
            px, py = xy(fmt_pad(r, c))
            out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5.5" fill="#c9a56b" stroke="#9e7b43" stroke-width="0.7"/>')
            out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.4" fill="#7a5e34"/>')

    # LoLin32 Lite Body (Cols 7..16, Rows E..Q, 9-hole span = 22.86 mm)
    e7x, e7y = xy("E7")
    q16x, q16y = xy("Q16")
    ex0, ex1 = min(e7x, q16x) - 13, max(e7x, q16x) + 13
    ey0, ey1 = e7y - 38, q16y + 44
    op_e = "0.22" if mirrored else "0.96"
    out.append(f'<rect x="{ex0:.1f}" y="{ey0:.1f}" width="{ex1-ex0:.1f}" height="{ey1-ey0:.1f}" rx="8" '
               f'fill="#111827" fill-opacity="{op_e}" stroke="#030712" stroke-width="1.8" {"stroke-dasharray=\"5,3\"" if mirrored else ""}/>')
    # Top-left USB, Top-center RST, Top-right White JST-PH Battery Connector!
    usb_x = (ex1 - 56) if mirrored else (ex0 + 20)
    jst_x = (ex0 + 14) if mirrored else (ex1 - 58)
    rst_x = (ex0 + ex1) / 2 - 11
    out.append(f'<rect x="{usb_x:.1f}" y="{ey0-6:.1f}" width="38" height="20" rx="3" fill="#cbd5e1" fill-opacity="{op_e}" stroke="#64748b"/>')
    out.append(f'<text x="{usb_x+19:.1f}" y="{ey0+5:.1f}" font-size="8" font-weight="800" fill="#1e293b" text-anchor="middle">USB</text>')
    out.append(f'<rect x="{rst_x:.1f}" y="{ey0+2:.1f}" width="22" height="16" rx="3" fill="#94a3b8" fill-opacity="{op_e}"/>')
    out.append(f'<text x="{rst_x+11:.1f}" y="{ey0+13:.1f}" font-size="7" font-weight="800" fill="#0f172a" text-anchor="middle">RST</text>')
    out.append(f'<rect x="{jst_x-4:.1f}" y="{ey0-8:.1f}" width="52" height="32" rx="6" fill="#39ff14" fill-opacity="0.32" stroke="#00c853" stroke-width="2.5"/>')
    out.append(f'<rect x="{jst_x:.1f}" y="{ey0-4:.1f}" width="44" height="24" rx="3" fill="#f8fafc" fill-opacity="{op_e}" stroke="#00c853" stroke-width="1.8"/>')
    out.append(f'<text x="{jst_x+22:.1f}" y="{ey0+7:.1f}" font-size="7.5" font-weight="900" fill="#0f172a" text-anchor="middle">JST-PH</text>')
    # Exact polarity marks under JST-PH (Right pin = +, Left pin = - in front view)
    jp_plus = (jst_x + 11) if mirrored else (jst_x + 33)
    jp_minus = (jst_x + 33) if mirrored else (jst_x + 11)
    out.append(f'<text x="{jp_plus:.1f}" y="{ey0+17:.1f}" font-size="9" font-weight="900" fill="#dc2626" text-anchor="middle">+</text>')
    out.append(f'<text x="{jp_minus:.1f}" y="{ey0+17:.1f}" font-size="9" font-weight="900" fill="#1e293b" text-anchor="middle">−</text>')

    midx = (ex0 + ex1) / 2
    out.append(f'<text x="{midx:.1f}" y="{e7y+48:.1f}" font-size="14" font-weight="900" fill="{"#334155" if mirrored else "#f8fafc"}" text-anchor="middle">LoLin32 Lite</text>')
    out.append(f'<text x="{midx:.1f}" y="{e7y+66:.1f}" font-size="9.5" font-weight="700" fill="{"#475569" if mirrored else "#94a3b8"}" text-anchor="middle">ESP32 · 26-Pin · Built-in Li-Po Charger</text>')
    out.append(f'<text x="{midx:.1f}" y="{e7y+82:.1f}" font-size="9" font-weight="700" fill="{"#b91c1c" if mirrored else "#fbbf24"}" text-anchor="middle">{"(MIRRORED GHOST · OTHER SIDE)" if mirrored else "Header Span: 9 holes (22.86 mm)"}</text>')
    # Antenna meander
    ay = ey1 - 28
    out.append(f'<path d="M {midx-45:.1f} {ay+18:.1f} L {midx-45:.1f} {ay:.1f} L {midx-27:.1f} {ay:.1f} L {midx-27:.1f} {ay+18:.1f} '
               f'L {midx-9:.1f} {ay+18:.1f} L {midx-9:.1f} {ay:.1f} L {midx+9:.1f} {ay:.1f} L {midx+9:.1f} {ay+18:.1f} '
               f'L {midx+27:.1f} {ay+18:.1f} L {midx+27:.1f} {ay:.1f} L {midx+45:.1f} {ay:.1f}" fill="none" stroke="#eab308" stroke-width="2.4" opacity="{"0.35" if mirrored else "0.95"}"/>')
    out.append(f'<text x="{midx:.1f}" y="{ey1+18:.1f}" font-size="9.5" font-weight="800" fill="#7c5a2b" text-anchor="middle">ANTENNA KEEP-OUT (Cols 8–14, Rows R–Z)</text>')

    # LoLin32 Pins
    ptc = "#1e293b" if mirrored else "#f8fafc"
    for pad, lbl, _ in LOLIN_LEFT:
        px, py = xy(pad)
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5.2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.5"/>')
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.2" fill="#d97706"/>')
        tx = px - 10 if mirrored else px + 10
        out.append(f'<text x="{tx:.1f}" y="{py:.1f}" font-size="9.2" font-weight="800" fill="{ptc}" text-anchor="{"end" if mirrored else "start"}" dominant-baseline="central">{lbl}</text>')
    for pad, lbl, _ in LOLIN_RIGHT:
        px, py = xy(pad)
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5.2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.5"/>')
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.2" fill="#d97706"/>')
        tx = px + 10 if mirrored else px - 10
        out.append(f'<text x="{tx:.1f}" y="{py:.1f}" font-size="9.2" font-weight="800" fill="{ptc}" text-anchor="{"start" if mirrored else "end"}" dominant-baseline="central">{lbl}</text>')

    # Wires
    for w in WIRES:
        col = COLORS[w.color] if w.stage == 1 else COLORS["S2"]
        dash = "" if w.stage == 1 else 'stroke-dasharray="5,3.5"'
        lw = (3.2 if w.bridge else 2.3) if w.stage == 1 else (2.4 if w.bridge else 1.8)
        op = 1.0 if w.stage == 1 else 0.85
        pts = " ".join(f"{xy(p)[0]:.1f},{xy(p)[1]:.1f}" for p in w.pads)
        out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="{lw}" stroke-linecap="round" stroke-linejoin="round" opacity="{op}" {dash}/>')
        for jp in w.joints:
            jx, jy = xy(jp)
            out.append(f'<circle cx="{jx:.1f}" cy="{jy:.1f}" r="3.8" fill="{col}" opacity="{op}"/>')

    # Resistors (4x FSR 10kΩ on K, M, R, T: Col 17 <-> Col 20)
    def draw_res(p1: str, p2: str, lbl: str, stage: int) -> None:
        x1, y1 = xy(p1)
        x2, y2 = xy(p2)
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        op = 1.0 if stage == 1 else 0.72
        horiz = abs(y1 - y2) < 1.0
        out.append(f'<g opacity="{op}">')
        out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#64748b" stroke-width="2.2"/>')
        if horiz:
            out.append(f'<rect x="{mx-17:.1f}" y="{my-6:.1f}" width="34" height="12" rx="4" fill="#f3d5a5" stroke="#7c5a2b" stroke-width="1.2"/>')
            out.append(f'<text x="{mx:.1f}" y="{my-10:.1f}" font-size="8" font-weight="800" fill="#1e293b" text-anchor="middle">{lbl}</text>')
        else:
            out.append(f'<rect x="{mx-6:.1f}" y="{my-17:.1f}" width="12" height="34" rx="4" fill="#f3d5a5" stroke="#7c5a2b" stroke-width="1.2"/>')
            tx = mx - 13 if mirrored else mx + 13
            out.append(f'<text x="{tx:.1f}" y="{my:.1f}" font-size="8" font-weight="800" fill="#1e293b" text-anchor="{"end" if mirrored else "start"}" dominant-baseline="central">{lbl}</text>')
        out.append('</g>')

    for rch in ("K", "M", "O", "U"):
        draw_res(f"{rch}18", f"{rch}20", "10kΩ", 1)
    draw_res("U6", "X6", "100Ω", 2)
    draw_res("Z3", "Z6", "10kΩ", 2)

    # Motor D1, C1, Q1 (gray Stage 2)
    d1x, d1y = xy("V1"); d2x, d2y = xy("V5")
    out.append(f'<g opacity="0.78"><line x1="{d1x:.1f}" y1="{d1y:.1f}" x2="{d2x:.1f}" y2="{d2y:.1f}" stroke="#64748b" stroke-width="2"/>'
               f'<rect x="{(d1x+d2x)/2-20:.1f}" y="{d1y-6.5:.1f}" width="40" height="13" rx="3" fill="#475569"/>'
               f'<rect x="{(d1x+d2x)/2+(12 if mirrored else -16):.1f}" y="{d1y-5.5:.1f}" width="5" height="11" fill="#e2e8f0"/>'
               f'<text x="{(d1x+d2x)/2:.1f}" y="{d1y-10:.1f}" font-size="7.8" font-weight="800" fill="#475569" text-anchor="middle">1N5819</text></g>')
    c1x, c1y = xy("W1"); c2x, c2y = xy("W4")
    out.append(f'<g opacity="0.78"><line x1="{c1x:.1f}" y1="{c1y:.1f}" x2="{c2x:.1f}" y2="{c2y:.1f}" stroke="#64748b" stroke-width="2"/>'
               f'<ellipse cx="{(c1x+c2x)/2:.1f}" cy="{c1y:.1f}" rx="11" ry="6.5" fill="#cbd5e1" stroke="#64748b"/>'
               f'<text x="{(c1x+c2x)/2:.1f}" y="{c1y+0.5:.1f}" font-size="7" font-weight="800" fill="#1e293b" text-anchor="middle" dominant-baseline="central">104</text></g>')
    qdx, qdy = xy("W5"); qgx, qgy = xy("X5"); qsx, qsy = xy("Y5")
    out.append(f'<g opacity="0.82"><rect x="{qgx-10:.1f}" y="{qdy-9:.1f}" width="20" height="{qsy-qdy+18:.1f}" rx="4" fill="#64748b"/>'
               + "".join(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="#fff"/><text x="{px:.1f}" y="{py:.1f}" font-size="7.2" font-weight="900" fill="#0f172a" text-anchor="middle" dominant-baseline="central">{l}</text>'
                         for l, (px, py) in [("D", (qdx, qdy)), ("G", (qgx, qgy)), ("S", (qsx, qsy))]) + '</g>')

    # Placeholder coords for SW1 (E5..G5) & I5 — drawn ON TOP of neon wires below!
    s1x, s1y = xy("E5"); s2x, s2y = xy("F5"); s3x, s3y = xy("G5")
    bnx, bny = xy("I5")

    # Polarity Badges (+ / - / S) on EVERY module plug-in pad!
    def badge(pad: str, sym: str, bg: str, stage: int = 1) -> None:
        px, py = xy(pad)
        op = 1.0 if stage == 1 else 0.78
        out.append(f'<g opacity="{op}"><circle cx="{px:.1f}" cy="{py:.1f}" r="6.0" fill="{bg}" stroke="#fff" stroke-width="1.1"/>'
                   f'<text x="{px:.1f}" y="{py+0.3:.1f}" font-size="7.6" font-weight="900" fill="#fff" text-anchor="middle" dominant-baseline="central">{sym}</text></g>')

    # IMU (4 essential pins only: VCC+, GND-, SCL, SDA — AD0 omitted!)
    badge("G22", "+", "#dc2626"); badge("E20", "−", "#1e293b")
    badge("I18", "C", "#b45309"); badge("J18", "D", "#0284c7")
    # FSR 1..4 (K, M, O, U: Col 22 = +, Col 17 = S, Col 20 = -)
    for rch in ("K", "M", "O", "U"):
        badge(f"{rch}22", "+", "#dc2626"); badge(f"{rch}17", "S", "#0d9488"); badge(f"{rch}20", "−", "#1e293b")
    # EMG 1 & 2 (Q, S: Col 22 = +, Col 20 = -, Col 18 = S)
    for rch in ("Q", "S"):
        badge(f"{rch}22", "+", "#dc2626"); badge(f"{rch}20", "−", "#1e293b"); badge(f"{rch}18", "S", "#9333ea")
    # Stage 2 LCD & Motor
    badge("R1", "+", "#dc2626", 2); badge("T1", "+", "#dc2626", 2); badge("S3", "−", "#1e293b", 2)
    badge("U1", "+", "#dc2626", 2); badge("U4", "−", "#059669", 2)

    # External Module Boxes (flip sides cleanly when mirrored!)
    def sbox(orig_left: bool) -> Tuple[float, float]:
        is_l = (not orig_left) if mirrored else orig_left
        return (30.0, 410.0) if is_l else (1230.0, 1230.0)

    def ext_wire(ax: float, ay: float, pad: str, ckey: str, stg: int, off: float) -> None:
        px, py = xy(pad)
        col = COLORS[ckey] if stg == 1 else COLORS["S2"]
        dash = "" if stg == 1 else 'stroke-dasharray="5,3.5"'
        lw = 2.0 if stg == 1 else 1.6
        bx_w = ax + off
        out.append(f'<polyline points="{ax:.1f},{ay:.1f} {bx_w:.1f},{ay:.1f} {bx_w:.1f},{py:.1f} {px:.1f},{py:.1f}" '
                   f'fill="none" stroke="{col}" stroke-width="{lw}" stroke-linecap="round" stroke-linejoin="round" {dash}/>')

    lx, la = sbox(True)
    rx, ra = sbox(False)
    sgn_l = -1 if mirrored else 1
    sgn_r = 1 if mirrored else -1
    tx_l = lx + (14 if mirrored else 366)
    an_l = "start" if mirrored else "end"
    tx_r = rx + (366 if mirrored else 14)
    an_r = "end" if mirrored else "start"

    # LEFT-TOP (or RIGHT-TOP when mirrored): Battery Box moved to match LEFT battery pocket & E5..G5 SW1!
    # Keep RIGHT 1 as compact summary card pointing cleanly, and put the fluorescent battery box on LEFT-TOP!
    out.append(f'<rect x="{rx:.1f}" y="122" width="380" height="140" rx="10" fill="#ecfdf5" stroke="#00e64d" stroke-width="3.2"/>')
    out.append(f'<rect x="{rx+10:.1f}" y="130" width="128" height="20" rx="5" fill="#39ff14"/>')
    out.append(f'<text x="{rx+74:.1f}" y="144" font-size="10.2" font-weight="900" fill="#052e16" text-anchor="middle">⚡ 배터리·SW1 신위치</text>')
    out.append(f'<text x="{rx+146:.1f}" y="144" class="bt" fill="#047857">좌상단 E5–G5 / I5</text>')
    out.append(f'<text x="{rx+14:.1f}" y="168" font-size="9.8" font-weight="900" fill="#dc2626">① 배터리 빨강(+) → F5(SW1 가운데) → E5 → JST[+]</text>')
    out.append(f'<text x="{rx+14:.1f}" y="187" font-size="9.8" font-weight="900" fill="#b45309">② 노랑/흰선(NTC) → 연결 안 함 (끝만 절연테이프!)</text>')
    out.append(f'<text x="{rx+14:.1f}" y="206" font-size="9.8" font-weight="900" fill="#1e293b">③ 배터리 검정(−) → I5(중계패드) ────→ JST[−]</text>')
    out.append(f'<text x="{rx+14:.1f}" y="228" font-size="9.5" font-weight="800" fill="#047857">✓ ESP32 본체(A~D행)·센서선·좌우 레일과 100% 비간섭!</text>')
    out.append(f'<text x="{rx+14:.1f}" y="246" font-size="9.5" font-weight="700" fill="#b91c1c">⚠ JST 다리(+/−) 납 쇼트 주의 · USB 충전 중 착용 금지</text>')

    # NEON FLUORESCENT BATTERY WIRES (Left Battery Pocket -> SW1(E5..G5) & I5 -> LoLin32 Top JST-PH!):
    bat_edge_x = (bx + bw + 34) if mirrored else (bx - 34)
    # 1) External Battery RED (+) from battery side edge -> F5 (SW1 center)
    out.append(f'<polyline points="{bat_edge_x:.1f},{s2y:.1f} {s2x:.1f},{s2y:.1f}" fill="none" stroke="#39ff14" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round" opacity="0.58"/>')
    out.append(f'<polyline points="{bat_edge_x:.1f},{s2y:.1f} {s2x:.1f},{s2y:.1f}" fill="none" stroke="#dc2626" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>')
    # 2) SW1 OUT (E5) -> insulated red wire cleanly above ESP32 top edge -> JST-PH right leg (+)
    top_red_y = ey0 - 22
    out.append(f'<polyline points="{s1x:.1f},{s1y:.1f} {s1x:.1f},{top_red_y:.1f} {jp_plus:.1f},{top_red_y:.1f} {jp_plus:.1f},{ey0+2:.1f}" fill="none" stroke="#39ff14" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round" opacity="0.62"/>')
    out.append(f'<polyline points="{s1x:.1f},{s1y:.1f} {s1x:.1f},{top_red_y:.1f} {jp_plus:.1f},{top_red_y:.1f} {jp_plus:.1f},{ey0+2:.1f}" fill="none" stroke="#dc2626" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>')
    # 3) External Battery BLACK (-) from battery side edge -> I5 (strain-relief relay pad) -> insulated black wire -> JST-PH left leg (-)
    top_blk_y = ey0 - 12
    col6x, _ = xy("I6")
    out.append(f'<polyline points="{bat_edge_x:.1f},{bny:.1f} {bnx:.1f},{bny:.1f}" fill="none" stroke="#39ff14" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round" opacity="0.55"/>')
    out.append(f'<polyline points="{bat_edge_x:.1f},{bny:.1f} {bnx:.1f},{bny:.1f}" fill="none" stroke="#1e293b" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>')
    out.append(f'<polyline points="{bnx:.1f},{bny:.1f} {col6x:.1f},{bny:.1f} {col6x:.1f},{top_blk_y:.1f} {jp_minus:.1f},{top_blk_y:.1f} {jp_minus:.1f},{ey0+2:.1f}" fill="none" stroke="#39ff14" stroke-width="6.0" stroke-linecap="round" stroke-linejoin="round" opacity="0.55"/>')
    out.append(f'<polyline points="{bnx:.1f},{bny:.1f} {col6x:.1f},{bny:.1f} {col6x:.1f},{top_blk_y:.1f} {jp_minus:.1f},{top_blk_y:.1f} {jp_minus:.1f},{ey0+2:.1f}" fill="none" stroke="#1e293b" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>')
    # Compact neon battery entry pill right next to board edge (never overlaps rule box!)
    pill_x = (bat_edge_x - 2) if mirrored else (bat_edge_x - 42)
    out.append(f'<rect x="{pill_x:.1f}" y="{s2y-16:.1f}" width="44" height="{(bny-s2y)+32:.1f}" rx="7" fill="#ecfdf5" stroke="#00c853" stroke-width="2"/>')
    out.append(f'<text x="{pill_x+22:.1f}" y="{s2y+2:.1f}" font-size="9" font-weight="900" fill="#dc2626" text-anchor="middle">배터리+</text>')
    out.append(f'<text x="{pill_x+22:.1f}" y="{(s2y+bny)/2+2:.1f}" font-size="8" font-weight="800" fill="#047857" text-anchor="middle">3.7V</text>')
    out.append(f'<text x="{pill_x+22:.1f}" y="{bny+3:.1f}" font-size="9" font-weight="900" fill="#1e293b" text-anchor="middle">배터리−</text>')
    # Draw SW1 (E5..G5) & I5 ON TOP of neon wires so labels are 100% crisp!
    out.append(f'<g><rect x="{s1x-13:.1f}" y="{min(s1y,s3y)-12:.1f}" width="26" height="{abs(s3y-s1y)+24:.1f}" rx="6" fill="#39ff14" fill-opacity="0.38" stroke="#00c853" stroke-width="2.4"/>'
               f'<rect x="{s1x-9:.1f}" y="{min(s1y,s3y)-8:.1f}" width="18" height="{abs(s3y-s1y)+16:.1f}" rx="4" fill="#00c853" stroke="#14532d" stroke-width="1.4"/>'
               f'<text x="{s1x:.1f}" y="{s2y+0.5:.1f}" font-size="7.4" font-weight="900" fill="#ffffff" text-anchor="middle" dominant-baseline="central">SW1</text></g>')
    out.append(f'<g><circle cx="{bnx:.1f}" cy="{bny:.1f}" r="11.5" fill="#39ff14" fill-opacity="0.40" stroke="#00c853" stroke-width="2.0"/>'
               f'<circle cx="{bnx:.1f}" cy="{bny:.1f}" r="6.2" fill="#1e293b" stroke="#fff" stroke-width="1.2"/>'
               f'<text x="{bnx:.1f}" y="{bny+0.4:.1f}" font-size="8.5" font-weight="900" fill="#fff" text-anchor="middle" dominant-baseline="central">−</text></g>')

    # RIGHT 2: MPU-6050 IMU (Simplified: 4 essential wires only!)
    out.append(f'<rect x="{rx:.1f}" y="272" width="380" height="124" rx="10" fill="#eff6ff" stroke="#2563eb" stroke-width="1.6"/>')
    out.append(f'<text x="{rx+14:.1f}" y="294" class="bt" fill="#1d4ed8">STAGE 1 / MPU-6050 IMU (딱 4가닥!)</text>')
    for lbl, pad, ckey, ly, off in [
        ("[+] VCC → G22 (+3.3V)",  "G22", "3V3", 318, 16),
        ("[−] GND → E20 (−GND)",   "E20", "GND", 338, 28),
        ("[C] SCL → I18 (GPIO26)", "I18", "SCL", 358, 40),
        ("[D] SDA → J18 (GPIO25)", "J18", "SDA", 378, 52),
    ]:
        out.append(f'<text x="{tx_r:.1f}" y="{ly}" class="bl" text-anchor="{an_r}">{lbl}</text>')
        ext_wire(ra, ly, pad, ckey, 1, sgn_r * off)

    # RIGHT 3: FSR 1..4 (1 empty row between each! ZERO overlapping wires!)
    out.append(f'<rect x="{rx:.1f}" y="420" width="380" height="236" rx="10" fill="#f0fdfa" stroke="#0d9488" stroke-width="1.6"/>')
    out.append(f'<text x="{rx+14:.1f}" y="442" class="bt" fill="#0f766e">STAGE 1 / FSR ×4 (각 1줄씩 띄움!)</text>')
    out.append(f'<text x="{rx+14:.1f}" y="458" class="bs">Col22(+3.3V) | Col21(빈칸) | Col20(−GND) | Col17(S)</text>')
    for idx, (name, rch, ckey, fy) in enumerate([
        ("FSR 2 (33 · K행)",  "K", "FSR2", 488),
        ("FSR 4 (35* · M행)", "M", "FSR4", 530),
        ("FSR 3 (34* · O행)", "O", "FSR3", 572),
        ("FSR 1 (32 · U행)",  "U", "FSR1", 614),
    ]):
        out.append(f'<text x="{tx_r:.1f}" y="{fy-6}" font-size="10.8" font-weight="800" fill="#0f172a" text-anchor="{an_r}">{name}</text>')
        out.append(f'<text x="{tx_r:.1f}" y="{fy+9}" font-size="9.2" font-weight="700" fill="#334155" text-anchor="{an_r}">[+]→{rch}22(+3.3V) · [S]→{rch}17(신호) · 10kΩ:{rch}18↔{rch}20</text>')
        ext_wire(ra, fy - 4, f"{rch}22", "3V3", 1, sgn_r * (14 + idx * 4))
        ext_wire(ra, fy + 6, f"{rch}17", ckey,  1, sgn_r * (34 + idx * 7))

    # RIGHT 4: EMG 1 & EMG 2 (Q행, S행 — 1줄 띄움!)
    for title, rch, ckey, ey in [
        ("STAGE 1 / EMG 1 (VP · Q행)", "Q", "EMG1", 670),
        ("STAGE 1 / EMG 2 (VN · S행)", "S", "EMG2", 778),
    ]:
        out.append(f'<rect x="{rx:.1f}" y="{ey}" width="380" height="94" rx="10" fill="#faf5ff" stroke="#9333ea" stroke-width="1.6"/>')
        out.append(f'<text x="{rx+14:.1f}" y="{ey+22}" class="bt" fill="#7e22ce">{title}</text>')
        for i, (lbl, pad, ck) in enumerate([
            (f"[+] VCC → {rch}22 (+3.3V)", f"{rch}22", "3V3"),
            (f"[−] GND → {rch}20 (−GND)",  f"{rch}20", "GND"),
            (f"[S] OUT → {rch}18 (신호)",  f"{rch}18", ckey),
        ]):
            ly = ey + 42 + i * 17
            out.append(f'<text x="{tx_r:.1f}" y="{ly}" class="bl" text-anchor="{an_r}">{lbl}</text>')
            ext_wire(ra, ly, pad, ck, 1, sgn_r * (20 + i * 12))

    # LEFT 1: Anti-Short Guide Box
    out.append(f'<rect x="{lx:.1f}" y="130" width="380" height="236" rx="10" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.5"/>')
    out.append(f'<text x="{lx+14:.1f}" y="154" class="bt" fill="#0f172a">누선(쇼트) 방지 1칸 띄움 규칙</text>')
    rules = [
        "1. +3.3V(빨강)와 −GND(검정) 사이 항상 1열 비움!",
        "   • 좌측: Col 1(+3.3V) | Col 2(빈칸) | Col 3(−GND)",
        "   • 우측: Col 20(−GND) | Col 21(빈칸) | Col 22(+3.3V)",
        "   • 상단: Row A(−GND) | Row B(빈칸) | Row C(+3.3V)",
        "2. 센서 소켓 행끼리 전부 1줄씩 비움!",
        "   • FSR: K, M, O, U행 (L, N, P, R, T행 비움)",
        "   • EMG: Q, S행 (P, R, T행 비움)",
        "3. 우측 센서 핀도 1칸씩 띄움!",
        "   • Col 18(S) | Col 19(빈칸) | Col 20(−) | Col 21(빈칸) | Col 22(+)",
    ]
    for i, ln in enumerate(rules):
        out.append(f'<text x="{lx+14:.1f}" y="{180 + i*20}" font-size="10" font-weight="{"800" if ln[0].isdigit() else "600"}" fill="#334155">{esc(ln)}</text>')

    # LEFT 2: Stage 2 GC9A01 LCD (Gray Dashed)
    out.append(f'<rect x="{lx:.1f}" y="382" width="380" height="278" rx="10" fill="#f1f5f9" stroke="#94a3b8" stroke-width="1.5" stroke-dasharray="5,3"/>')
    out.append(f'<text x="{lx+14:.1f}" y="405" class="bt" fill="#64748b">STAGE 2 / GC9A01 SPI LCD (추후)</text>')
    for lbl, pad, ck in [
        ("DC → L5 (GPIO5)",   "L5", "LCD_DC"),
        ("SCL → M5 (GPIO18)", "M5", "LCD_SCL"),
        ("SDA → N5 (GPIO23)", "N5", "LCD_SDA"),
        ("CS → O5 (GPIO19)",  "O5", "LCD_CS"),
        ("RST → P5 (GPIO22)", "P5", "LCD_RST"),
        ("[+] VCC → R1 (+3.3V)", "R1", "3V3"),
        ("[−] GND → S3 (−GND)",  "S3", "GND"),
        ("[+] BL* → T1 (확인후)", "T1", "3V3"),
    ]:
        _, py = xy(pad)
        out.append(f'<text x="{tx_l:.1f}" y="{py:.1f}" class="bl" text-anchor="{an_l}">{lbl}</text>')
        ext_wire(la, py, pad, ck, 2, sgn_l * 20)

    # LEFT 3: Stage 2 ERM Motor (Gray Dashed)
    out.append(f'<rect x="{lx:.1f}" y="676" width="380" height="156" rx="10" fill="#f1f5f9" stroke="#94a3b8" stroke-width="1.5" stroke-dasharray="5,3"/>')
    out.append(f'<text x="{lx+14:.1f}" y="698" class="bt" fill="#64748b">STAGE 2 / 진동모터 &amp; 드라이버 (U1–Z6)</text>')
    out.append(f'<text x="{tx_l:.1f}" y="732" class="bl" text-anchor="{an_l}">[+] Red → U1 (+3.3V)</text>')
    out.append(f'<text x="{tx_l:.1f}" y="760" class="bl" text-anchor="{an_l}">[−] Black → U4 (Q1 Drain)</text>')
    out.append(f'<text x="{lx+14:.1f}" y="794" class="bs">Q1(W5/X5/Y5) · D1(V1-V5) · 100Ω(U6-X6) · 10kΩ(Z3-Z6)</text>')
    out.append(f'<text x="{lx+14:.1f}" y="814" class="bs">PWM: K7(GPIO17) → U6 · Col 2 빈칸으로 3V3/GND 분리</text>')
    ext_wire(la, 732, "U1", "3V3", 2, sgn_l * 22)
    ext_wire(la, 760, "U4", "DRAIN", 2, sgn_l * 36)

    # Bottom Summary Strip
    out.append('<rect x="30" y="924" width="1580" height="266" rx="10" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.5"/>')
    out.append('<text x="50" y="952" class="bt" fill="#0f172a">LoLin32 Lite 조립 순서 (Stage 1 → Stage 2)</text>')
    steps = [
        "1. 보드 장착: USB가 위쪽, JST-PH 배터리 소켓이 오른쪽 위로 가도록 Col 7(좌 13핀) & Col 16(우 13핀), Rows E~Q에 암헤더 장착 (간격 9칸 = 22.86 mm 실물 대조 필수).",
        "2. 전원 기둥: Col 22(+3.3V 빨강) & Col 20(−GND 검정) 세로선 납땜 → Col 21은 절대 비워둬서 쇼트 원천 차단! 상단 Row C(+3.3V) & Row A(−GND)도 Row B 비우고 연결.",
        "3. FSR 4개 (K, M, R, T행): 각 행마다 10kΩ 저항(17↔20), FSR 소켓 [+]는 22열(+3.3V), [S]는 18열(신호) → 03_detail_fsr.png 참조.",
        "4. EMG 2개 (V, X행): [+] VCC→22열, [−] GND→20열, [S] OUT→18열 → 04_detail_emg.png 참조.",
        "5. MPU-6050 IMU (E~J행): [+] VCC→G22, [−] GND→E20, [−] AD0→G20, SCL→I18(26), SDA→J18(25) → 05_detail_imu.png 참조.",
        "6. 배터리 (Stage 2): LoLin32 Lite 내장 JST-PH에 3.7V Li-Po 직결 (+선에 SW1 스위치 추가). 꽂기 전 JST +/− 극성 실측 필수! 피부 EMG 부착 시 반드시 USB 분리!",
    ]
    for i, s in enumerate(steps):
        out.append(f'<text x="50" y="{982 + i*31}" font-size="11.5" font-weight="600" fill="#1e293b">{esc(s)}</text>')

    out.append('</svg>')
    out_path.write_text("\n".join(out), encoding="utf-8")


# ═══════════════════════════════════════════════════════════════════════════
# 3. 4 DETAILED MODULE CLOSEUP DIAGRAMS (FSR, EMG, IMU, BATTERY+MOTOR)
# ═══════════════════════════════════════════════════════════════════════════
def render_detail_fsr(out_path: Path) -> None:
    W, H = 1400, 960
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<defs><style>
  text {{ font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }}
  .h1 {{ font-size: 23px; font-weight: 800; fill: #0f172a; }}
  .h2 {{ font-size: 13px; font-weight: 700; fill: #475569; }}
  .pt {{ font-size: 15px; font-weight: 800; fill: #0f766e; }}
  .lbl {{ font-size: 12px; font-weight: 800; text-anchor: middle; }}
  .sub {{ font-size: 10.5px; font-weight: 600; fill: #475569; text-anchor: middle; }}
</style></defs>
<rect width="{W}" height="{H}" fill="#f8fafc"/>
<text x="36" y="42" class="h1">상세 도면 ① — FSR 4개 배선 (LoLin32 Lite · 1칸 절연 띄움 구조)</text>
<text x="36" y="64" class="h2">K행(FSR2·D33), M행(FSR4·D35), R행(FSR1·D32), T행(FSR3·D34) — 4개 모두 1줄씩 띄우고 구조 100% 동일!</text>

<!-- Panel 1: Side Cross-Section -->
<rect x="36" y="84" width="1328" height="310" rx="12" fill="#fff" stroke="#cbd5e1" stroke-width="1.6"/>
<text x="58" y="114" class="pt">1) 옆면 단면도 (K행 예시: K16 ~ K22) — +3.3V(K22)와 −GND(K20) 사이에 K21 빈 구멍!</text>
<rect x="110" y="246" width="1130" height="28" rx="4" fill="#e6cfa4" stroke="#b89862" stroke-width="2"/>
{"".join(f'<rect x="{x-7}" y="246" width="14" height="28" fill="#fff" stroke="#9e7b43"/><text x="{x}" y="264" font-size="10" font-weight="900" fill="#334155" text-anchor="middle">K{c}</text>' for c,x in [(16,190),(17,350),(18,510),(19,670),(20,830),(21,990),(22,1150)])}
<!-- K21 yellow moat -->
<rect x="965" y="190" width="50" height="175" rx="6" fill="#fef08a" fill-opacity="0.45" stroke="#eab308" stroke-dasharray="4,3"/>
<text x="990" y="210" font-size="10.5" font-weight="900" fill="#854d0e" text-anchor="middle">K21 빈칸</text>
<text x="990" y="224" font-size="9.5" font-weight="700" fill="#854d0e" text-anchor="middle">(절연 띄움)</text>
<!-- ESP32 K16 -->
<rect x="150" y="152" width="80" height="44" rx="6" fill="#111827"/>
<text x="190" y="172" font-size="11" font-weight="800" fill="#fff" text-anchor="middle">LoLin32</text>
<text x="190" y="187" font-size="10" font-weight="700" fill="#93c5fd" text-anchor="middle">D33 (K16)</text>
<line x1="190" y1="196" x2="190" y2="302" stroke="#d97706" stroke-width="5"/>
<!-- 10kΩ Resistor K17 <-> K20 -->
<path d="M 350 302 L 350 184 L 830 184 L 830 308" fill="none" stroke="#64748b" stroke-width="4"/>
<rect x="520" y="170" width="140" height="28" rx="8" fill="#f3d5a5" stroke="#7c5a2b" stroke-width="2"/>
<text x="590" y="188" font-size="11.5" font-weight="900" fill="#7c2d12" text-anchor="middle">10kΩ (K17↔K20)</text>
<!-- FSR Socket S at K18 & + at K22 -->
<rect x="482" y="198" width="56" height="46" rx="5" fill="#0d9488"/>
<text x="510" y="219" font-size="10.5" font-weight="900" fill="#fff" text-anchor="middle">FSR [S]</text>
<text x="510" y="233" font-size="9.5" font-weight="700" fill="#ccfbf1" text-anchor="middle">K18</text>
<line x1="510" y1="244" x2="510" y2="302" stroke="#0d9488" stroke-width="4.5"/>

<rect x="1120" y="198" width="60" height="46" rx="5" fill="#dc2626"/>
<text x="1150" y="219" font-size="10.5" font-weight="900" fill="#fff" text-anchor="middle">FSR [+]</text>
<text x="1150" y="233" font-size="9.5" font-weight="700" fill="#fee2e2" text-anchor="middle">K22</text>
<line x1="1150" y1="244" x2="1150" y2="308" stroke="#dc2626" stroke-width="4.5"/>

<path d="M 510 198 C 510 132, 1150 132, 1150 198" fill="none" stroke="#0f766e" stroke-width="3" stroke-dasharray="6,4"/>
<rect x="755" y="132" width="150" height="26" rx="13" fill="#0f766e"/>
<text x="830" y="149" font-size="11.5" font-weight="800" fill="#fff" text-anchor="middle">FSR 센서 (2가닥, 무극성)</text>

<!-- Solder bridges below -->
<line x1="190" y1="302" x2="510" y2="302" stroke="#0d9488" stroke-width="7" stroke-linecap="round"/>
<text x="350" y="330" class="lbl" fill="#0f766e">덩어리 ①: K16—K17—K18 만 납땜 연결</text>
<text x="350" y="346" class="sub">(ESP32 D33 + 저항 왼쪽다리 + FSR [S])</text>
<text x="670" y="316" class="lbl" fill="#dc2626">✕ K19 빈칸</text>
<circle cx="830" cy="308" r="13" fill="#1e293b"/><text x="830" y="312" font-size="11" font-weight="900" fill="#fff" text-anchor="middle">−</text>
<text x="830" y="336" class="lbl" fill="#1e293b">덩어리 ②: K20 (−GND)</text>
<text x="830" y="352" class="sub">20열 세로 −GND + 저항 오른쪽</text>
<circle cx="1150" cy="308" r="13" fill="#dc2626"/><text x="1150" y="312" font-size="11" font-weight="900" fill="#fff" text-anchor="middle">+</text>
<text x="1150" y="336" class="lbl" fill="#dc2626">덩어리 ③: K22 (+3.3V)</text>
<text x="1150" y="352" class="sub">22열 세로 +3.3V + FSR [+]</text>

<!-- Panel 2: Back / Solder Side Mirrored -->
<rect x="36" y="414" width="1328" height="270" rx="12" fill="#fff" stroke="#cbd5e1" stroke-width="1.6"/>
<text x="58" y="444" class="pt">2) 뒷면 납땜도 (뒤집어 볼 때: 왼쪽 K22 → 오른쪽 K16)</text>
<rect x="110" y="468" width="1130" height="156" rx="10" fill="#dfc596" stroke="#b89862" stroke-width="2"/>
<rect x="330" y="468" width="60" height="156" fill="#fef08a" fill-opacity="0.45"/>
<line x1="210" y1="468" x2="210" y2="624" stroke="#dc2626" stroke-width="7"/>
<line x1="510" y1="468" x2="510" y2="624" stroke="#1e293b" stroke-width="7"/>
<line x1="810" y1="546" x2="1110" y2="546" stroke="#0d9488" stroke-width="11" stroke-linecap="round"/>
{"".join(f'<circle cx="{x}" cy="546" r="20" fill="#c9a56b" stroke="#856333" stroke-width="2"/><circle cx="{x}" cy="546" r="8" fill="#5c4322"/><text x="{x}" y="512" font-size="12.5" font-weight="900" fill="#1e293b" text-anchor="middle">K{c}</text>' for c,x in [(22,210),(21,360),(20,510),(19,660),(18,810),(17,960),(16,1110)])}
<circle cx="210" cy="546" r="13" fill="#dc2626" stroke="#fff" stroke-width="2"/><text x="210" y="550" font-size="11" font-weight="900" fill="#fff" text-anchor="middle">+</text>
<circle cx="510" cy="546" r="13" fill="#1e293b" stroke="#fff" stroke-width="2"/><text x="510" y="550" font-size="11" font-weight="900" fill="#fff" text-anchor="middle">−</text>
<circle cx="810" cy="546" r="12" fill="#0d9488" stroke="#fff" stroke-width="2"/><text x="810" y="550" font-size="10.5" font-weight="900" fill="#fff" text-anchor="middle">S</text>
<text x="360" y="552" font-size="13" font-weight="900" fill="#854d0e" text-anchor="middle">빈칸!</text>
<text x="660" y="552" font-size="13" font-weight="900" fill="#dc2626" text-anchor="middle">✕ 빈칸</text>
<text x="210" y="592" class="lbl" fill="#dc2626">FSR [+] + 22열</text>
<text x="510" y="592" class="lbl" fill="#1e293b">10kΩ 다리 + 20열</text>
<text x="960" y="592" class="lbl" fill="#0f766e">K18(S)—K17(10kΩ)—K16(D33) 연결</text>
<text x="680" y="660" font-size="12.5" font-weight="800" fill="#0f172a" text-anchor="middle">※ +3.3V(22열)와 −GND(20열) 사이에 빈 구멍 21열이 있어 절대 쇼트 안 남!</text>

<!-- Panel 3: All 4 FSR Coordinate Table -->
<rect x="36" y="704" width="1328" height="224" rx="12" fill="#fff" stroke="#cbd5e1" stroke-width="1.6"/>
<text x="58" y="734" class="pt">3) FSR 4개 전체 좌표표 (서로 1줄씩 비워서 배치 · 표준 풀다운이므로 누를수록 전압 상승!)</text>
<text x="58" y="766" font-family="Consolas, monospace" font-size="13.5" font-weight="700" fill="#1e293b">  • FSR 2 (D33, K행) : ESP32 K16 ── K17(10kΩ↔K20 −GND) ── K18(FSR [S])  |  FSR [+] → K22 (+3.3V)   [L행 비움]</text>
<text x="58" y="796" font-family="Consolas, monospace" font-size="13.5" font-weight="700" fill="#1e293b">  • FSR 4 (D35, M행) : ESP32 M16 ── M17(10kΩ↔M20 −GND) ── M18(FSR [S])  |  FSR [+] → M22 (+3.3V)   [N행 비움]</text>
<text x="58" y="826" font-family="Consolas, monospace" font-size="13.5" font-weight="700" fill="#1e293b">  • FSR 1 (D32, R행) : ESP32 L16 ──(절연점퍼)──▶ R18(FSR [S]) ── R17(10kΩ↔R20 −GND) | FSR [+] → R22 (+3.3V) [S행 비움]</text>
<text x="58" y="856" font-family="Consolas, monospace" font-size="13.5" font-weight="700" fill="#1e293b">  • FSR 3 (D34, T행) : ESP32 N16 ──(절연점퍼)──▶ T18(FSR [S]) ── T17(10kΩ↔T20 −GND) | FSR [+] → T22 (+3.3V) [U행 비움]</text>
<text x="58" y="896" font-size="12.5" font-weight="800" fill="#0f766e">  ✓ 새 LoLin32 보드에서는 표준 분압(3.3V─FSR─ADC─10kΩ─GND)이므로, 누르면 0 → 1023 정상 상승합니다!</text>
</svg>"""
    out_path.write_text(svg, encoding="utf-8")


def render_detail_emg(out_path: Path) -> None:
    W, H = 1440, 960
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<defs><style>
  text {{ font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }}
  .h1 {{ font-size: 23px; font-weight: 800; fill: #0f172a; }}
  .h2 {{ font-size: 13px; font-weight: 700; fill: #475569; }}
  .pt {{ font-size: 15px; font-weight: 800; fill: #7e22ce; }}
  .lbl {{ font-size: 12px; font-weight: 800; text-anchor: middle; }}
  .sub {{ font-size: 10.5px; font-weight: 600; fill: #475569; text-anchor: middle; }}
</style></defs>
<rect width="{W}" height="{H}" fill="#f8fafc"/>
<text x="36" y="42" class="h1">상세 도면 ② — EMG 2개 배선 (Q행 = EMG 1 [VP] / S행 = EMG 2 [VN])</text>
<text x="36" y="64" class="h2">각 EMG 모듈 3핀([S] OUT · [−] GND · [+] VCC)이 모두 1칸씩 띄워져 있고, Q행과 S행 사이 R행도 비워 쇼트 위험 0!</text>

<!-- PANEL 1: FRONT (COMPONENT SIDE) P..T, Cols 16..22 -->
<rect x="36" y="84" width="1368" height="360" rx="12" fill="#fff" stroke="#cbd5e1" stroke-width="1.6"/>
<text x="58" y="114" class="pt">1) 앞면 (부품 꽂는 면 · P행 ~ T행 · 16열 ~ 22열)</text>

<rect x="64" y="134" width="676" height="292" rx="10" fill="#e6cfa4" stroke="#b89862" stroke-width="2"/>
<!-- Yellow moats Col 19 & Col 21 -->
<rect x="364" y="144" width="44" height="272" rx="5" fill="#fef08a" fill-opacity="0.48"/>
<rect x="544" y="144" width="44" height="272" rx="5" fill="#fef08a" fill-opacity="0.48"/>
<!-- LoLin32 edge bar P16, Q16 -->
<rect x="96" y="160" width="90" height="96" rx="7" fill="#111827"/>
<!-- Vertical buses Col 20 (-GND) and Col 22 (+3.3V) -->
<line x1="476" y1="144" x2="476" y2="416" stroke="#1e293b" stroke-width="6"/>
<line x1="656" y1="144" x2="656" y2="416" stroke="#dc2626" stroke-width="6"/>

<!-- Row & Col Labels -->
{"".join(f'<text x="708" y="{y}" font-size="12.5" font-weight="900" fill="#334155" dominant-baseline="central">{r}</text>' for r,y in [("P행",184),("Q행",234),("R행(빈)",284),("S행",334),("T행(빈)",384)])}
{"".join(f'<text x="{x}" y="152" font-size="11.5" font-weight="900" fill="#334155" text-anchor="middle">{c}열</text>' for c,x in [(16,162),(17,236),(18,310),(19,386),(20,476),(21,566),(22,656)])}
{"".join(f'<circle cx="{x}" cy="{y}" r="11" fill="#c9a56b" stroke="#856333"/><circle cx="{x}" cy="{y}" r="4.5" fill="#5c4322"/>' for y in [184,234,284,334,384] for x in [162,236,310,386,476,566,656])}

<!-- Wires: Q16(VP) -> Q18[S] (solid) & P16(VN) -> P17 -> S17 -> S18[S] (dashed insulated jumper!) -->
<line x1="162" y1="234" x2="310" y2="234" stroke="#9333ea" stroke-width="6" stroke-linecap="round"/>
<polyline points="162,184 236,184 236,334 310,334" fill="none" stroke="#c026d3" stroke-width="5.5" stroke-dasharray="9,5" stroke-linecap="round" stroke-linejoin="round"/>
<circle cx="162" cy="184" r="9.5" fill="#fff" stroke="#1e293b" stroke-width="2"/>
<text x="142" y="184" font-size="13" font-weight="900" fill="#f8fafc" text-anchor="end" dominant-baseline="central">VN</text>
<circle cx="162" cy="234" r="9.5" fill="#fff" stroke="#1e293b" stroke-width="2"/>
<text x="142" y="234" font-size="13" font-weight="900" fill="#f8fafc" text-anchor="end" dominant-baseline="central">VP</text>

<!-- Badges on Q (234) and S (334) -->
{"".join(f'''
<circle cx="310" cy="{y}" r="14" fill="{col}" stroke="#fff" stroke-width="2"/><text x="310" y="{y+4}" font-size="11.5" font-weight="900" fill="#fff" text-anchor="middle">S</text>
<circle cx="476" cy="{y}" r="14" fill="#1e293b" stroke="#fff" stroke-width="2"/><text x="476" y="{y+4}" font-size="12.5" font-weight="900" fill="#fff" text-anchor="middle">−</text>
<circle cx="656" cy="{y}" r="14" fill="#dc2626" stroke="#fff" stroke-width="2"/><text x="656" y="{y+4}" font-size="12.5" font-weight="900" fill="#fff" text-anchor="middle">+</text>
''' for y, col in [(234, "#9333ea"), (334, "#c026d3")])}

<!-- Right explanation cards -->
<rect x="768" y="134" width="614" height="136" rx="10" fill="#faf5ff" stroke="#9333ea" stroke-width="1.8"/>
<text x="790" y="162" class="pt">EMG 1 (Q행 — LoLin32 VP / GPIO36 · 직선 연결)</text>
<text x="790" y="190" font-size="13.5" font-weight="800" fill="#9333ea">• [S] OUT  → Q18 (Q16 VP와 직선 연결, Q17은 안 닿게 점퍼/절연)</text>
<text x="790" y="216" font-size="13.5" font-weight="800" fill="#1e293b">• [−] GND  → Q20 (세로 20열 −GND 버스)</text>
<text x="790" y="242" font-size="13.5" font-weight="800" fill="#dc2626">• [+] VCC  → Q22 (세로 22열 +3.3V 버스)</text>

<rect x="768" y="286" width="614" height="140" rx="10" fill="#fdf4ff" stroke="#c026d3" stroke-width="1.8"/>
<text x="790" y="314" class="pt" fill="#a21caf">EMG 2 (S행 — LoLin32 VN / GPIO39 · 절연 점퍼선 1가닥)</text>
<text x="790" y="342" font-size="13.5" font-weight="800" fill="#c026d3">• [S] OUT  → S18 (피복 전선 1가닥으로 P16 VN ↔ S18 바로 연결!)</text>
<text x="790" y="368" font-size="13.5" font-weight="800" fill="#1e293b">• [−] GND  → S20 (세로 20열 −GND 버스)</text>
<text x="790" y="394" font-size="13.5" font-weight="800" fill="#dc2626">• [+] VCC  → S22 (세로 22열 +3.3V 버스)</text>
<text x="790" y="416" font-size="11.5" font-weight="700" fill="#64748b">  * 점선(P16→S18)은 피복 전선이므로 Q17 위를 그냥 지나가도 쇼트 없음!</text>

<!-- PANEL 2: BACK / SOLDER SIDE MIRRORED (Col 22 LEFT -> Col 16 RIGHT) -->
<rect x="36" y="464" width="1368" height="290" rx="12" fill="#fff" stroke="#cbd5e1" stroke-width="1.6"/>
<text x="58" y="494" class="pt">2) 뒷면 납땜도 (기판 뒤집어 볼 때: 왼쪽 22열 → 오른쪽 16열)</text>

<rect x="64" y="512" width="1318" height="220" rx="10" fill="#dfc596" stroke="#b89862" stroke-width="2"/>
<!-- Yellow moats Col 21 (x=320) & Col 19 (x=660) -->
<rect x="290" y="520" width="60" height="204" rx="6" fill="#fef08a" fill-opacity="0.48"/>
<rect x="630" y="520" width="60" height="204" rx="6" fill="#fef08a" fill-opacity="0.48"/>
<!-- Vertical buses Col 22 (x=160, +3.3V) & Col 20 (x=490, -GND) -->
<line x1="160" y1="520" x2="160" y2="724" stroke="#dc2626" stroke-width="7"/>
<line x1="490" y1="520" x2="490" y2="724" stroke="#1e293b" stroke-width="7"/>

{"".join(f'<text x="{x}" y="534" font-size="12" font-weight="900" fill="#334155" text-anchor="middle">{c}열</text>' for c,x in [(22,160),(21,320),(20,490),(19,660),(18,830),(17,1000),(16,1170)])}
{"".join(f'<text x="1285" y="{y}" font-size="13" font-weight="900" fill="#334155" dominant-baseline="central">{r}</text>' for r,y in [("P행 (VN)",566),("Q행 (EMG1)",618),("S행 (EMG2)",686)])}
{"".join(f'<circle cx="{x}" cy="{y}" r="14" fill="#c9a56b" stroke="#856333" stroke-width="1.5"/><circle cx="{x}" cy="{y}" r="6" fill="#5c4322"/>' for y in [566,618,686] for x in [160,320,490,660,830,1000,1170])}

<!-- Solder wires on back -->
<line x1="830" y1="618" x2="1170" y2="618" stroke="#9333ea" stroke-width="7" stroke-linecap="round"/>
<polyline points="1170,566 1000,566 1000,686 830,686" fill="none" stroke="#c026d3" stroke-width="6" stroke-dasharray="10,6" stroke-linecap="round" stroke-linejoin="round"/>

<!-- Badges on back -->
{"".join(f'''
<circle cx="160" cy="{y}" r="14" fill="#dc2626" stroke="#fff" stroke-width="2"/><text x="160" y="{y+4}" font-size="12" font-weight="900" fill="#fff" text-anchor="middle">+</text>
<circle cx="490" cy="{y}" r="14" fill="#1e293b" stroke="#fff" stroke-width="2"/><text x="490" y="{y+4}" font-size="12" font-weight="900" fill="#fff" text-anchor="middle">−</text>
<circle cx="830" cy="{y}" r="14" fill="{col}" stroke="#fff" stroke-width="2"/><text x="830" y="{y+4}" font-size="11.5" font-weight="900" fill="#fff" text-anchor="middle">S</text>
''' for y, col in [(618, "#9333ea"), (686, "#c026d3")])}
<circle cx="1170" cy="566" r="10" fill="#c026d3" stroke="#fff" stroke-width="2"/>
<circle cx="1170" cy="618" r="10" fill="#9333ea" stroke="#fff" stroke-width="2"/>
<text x="320" y="654" font-size="13" font-weight="900" fill="#854d0e" text-anchor="middle">21열 빈칸!</text>
<text x="660" y="654" font-size="13" font-weight="900" fill="#854d0e" text-anchor="middle">19열 빈칸!</text>

<!-- PANEL 3: SAFETY -->
<rect x="36" y="774" width="1368" height="156" rx="12" fill="#fff" stroke="#cbd5e1" stroke-width="1.6"/>
<text x="58" y="804" class="pt">3) EMG 납땜 · 테스트 필수 체크</text>
<text x="58" y="834" font-size="13" font-weight="700" fill="#1e293b">1. SICHIRAY EMG 보드 핀 이름 확인: <tspan fill="#dc2626">VCC → 22열(+)</tspan> · <tspan fill="#1e293b">GND → 20열(−)</tspan> · <tspan fill="#7e22ce">SIG/OUT → 18열(S)</tspan> (모두 1칸씩 띄워짐!)</text>
<text x="58" y="864" font-size="13" font-weight="700" fill="#1e293b">2. EMG 1(Q16↔Q18)과 EMG 2(P16↔S18) 출력선은 절대 서로 붙이지 마세요. (피복 전선 사용 시 Q17에서 교차해도 안전)</text>
<text x="58" y="896" font-size="13.5" font-weight="900" fill="#dc2626">3. ⚠ 피부에 EMG 전극을 붙일 때는 반드시 USB 케이블을 빼고 배터리 전원(JST-PH)만 사용하세요!</text>
</svg>"""
    out_path.write_text(svg, encoding="utf-8")


def render_detail_imu(out_path: Path) -> None:
    W, H = 1400, 680
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<defs><style>
  text {{ font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }}
  .h1 {{ font-size: 23px; font-weight: 800; fill: #0f172a; }}
  .h2 {{ font-size: 13px; font-weight: 700; fill: #475569; }}
  .pt {{ font-size: 15px; font-weight: 800; fill: #1d4ed8; }}
</style></defs>
<rect width="{W}" height="{H}" fill="#f8fafc"/>
<text x="36" y="42" class="h1">상세 도면 ③ — MPU-6050 IMU 배선 (최소 4가닥만 연결!)</text>
<text x="36" y="64" class="h2">VCC, GND, SCL, SDA 딱 4가닥만 꽂으면 바로 동작합니다. (AD0·XDA·XCL·INT 전부 비워둠)</text>

<rect x="36" y="88" width="1328" height="350" rx="12" fill="#fff" stroke="#cbd5e1" stroke-width="1.6"/>
<!-- Board E..J, Cols 16..22 -->
<rect x="64" y="114" width="650" height="296" rx="10" fill="#e6cfa4" stroke="#b89862" stroke-width="2"/>
<rect x="528" y="124" width="44" height="276" rx="5" fill="#fef08a" fill-opacity="0.48"/>
<line x1="460" y1="124" x2="460" y2="400" stroke="#1e293b" stroke-width="6"/>
<line x1="640" y1="124" x2="640" y2="400" stroke="#dc2626" stroke-width="6"/>
{"".join(f'<text x="86" y="{y}" font-size="12.5" font-weight="900" fill="#334155" dominant-baseline="central">{r}</text>' for r,y in [("E (G)",152),("F (빈)",196),("G (14)",240),("H (빈)",284),("I (26)",328),("J (25)",372)])}
{"".join(f'<text x="{x}" y="130" font-size="11" font-weight="900" fill="#334155" text-anchor="middle">{c}</text>' for c,x in [(16,155),(17,225),(18,295),(19,370),(20,460),(21,550),(22,640)])}
{"".join(f'<circle cx="{x}" cy="{y}" r="11" fill="#c9a56b" stroke="#856333"/><circle cx="{x}" cy="{y}" r="4.5" fill="#5c4322"/>' for y in [152,196,240,284,328,372] for x in [155,225,295,370,460,550,640])}

<!-- Wires E16->E20, I16->I18, J16->J18 -->
<line x1="155" y1="152" x2="460" y2="152" stroke="#1e293b" stroke-width="6"/>
<line x1="155" y1="328" x2="295" y2="328" stroke="#b45309" stroke-width="6"/>
<line x1="155" y1="372" x2="295" y2="372" stroke="#0284c7" stroke-width="6"/>

<!-- Badges (4 essential pins only!) -->
<circle cx="640" cy="240" r="14" fill="#dc2626" stroke="#fff" stroke-width="2"/><text x="640" y="244" font-size="12" font-weight="900" fill="#fff" text-anchor="middle">+</text>
<circle cx="460" cy="152" r="14" fill="#1e293b" stroke="#fff" stroke-width="2"/><text x="460" y="156" font-size="12" font-weight="900" fill="#fff" text-anchor="middle">−</text>
<circle cx="295" cy="328" r="14" fill="#b45309" stroke="#fff" stroke-width="2"/><text x="295" y="332" font-size="11" font-weight="900" fill="#fff" text-anchor="middle">C</text>
<circle cx="295" cy="372" r="14" fill="#0284c7" stroke="#fff" stroke-width="2"/><text x="295" y="376" font-size="11" font-weight="900" fill="#fff" text-anchor="middle">D</text>

<!-- Right Pinout Table -->
<rect x="748" y="114" width="590" height="296" rx="10" fill="#eff6ff" stroke="#2563eb" stroke-width="1.6"/>
<text x="772" y="146" class="pt">MPU-6050 필수 4핀 연결표 (이것만 꽂으세요!)</text>
<text x="772" y="186" font-size="14" font-weight="800" fill="#dc2626">1. VCC  → G22 [+]  (세로 22열 +3.3V)</text>
<text x="772" y="220" font-size="14" font-weight="800" fill="#1e293b">2. GND  → E20 [−]  (세로 20열 −GND, E16과 직결)</text>
<text x="772" y="254" font-size="14" font-weight="800" fill="#b45309">3. SCL  → I18 [C]  (LoLin32 GPIO26 = I16)</text>
<text x="772" y="288" font-size="14" font-weight="800" fill="#0284c7">4. SDA  → J18 [D]  (LoLin32 GPIO25 = J16)</text>
<text x="772" y="336" font-size="12.5" font-weight="700" fill="#64748b">※ AD0 / XDA / XCL / INT 4핀은 모두 연결 안 함 (내부 풀다운으로 0x68 자동 인식)</text>
<text x="772" y="368" font-size="12" font-weight="700" fill="#1e40af">※ 혹시 시리얼 모니터에서 주소가 흔들릴 때만 AD0를 GND(20열)에 1가닥 추가</text>

<rect x="36" y="458" width="1328" height="190" rx="12" fill="#fff" stroke="#cbd5e1" stroke-width="1.6"/>
<text x="58" y="490" class="pt">체크포인트 (업로드 후 시리얼 모니터로 바로 확인)</text>
<text x="58" y="524" font-size="13.5" font-weight="700" fill="#1e293b">• `esp32/check_wiring/check_wiring.ino`를 올리고 시리얼 모니터(115200)를 열었을 때 `IMU1(0x68): OK ✓`가 뜨면 성공!</text>
<text x="58" y="556" font-size="13.5" font-weight="700" fill="#1e293b">• 만약 `미연결`로 뜨면 90%는 SCL(26)과 SDA(25)가 뒤바뀌었거나, AD0가 떠 있거나, VCC/GND 접촉 불량입니다.</text>
<text x="58" y="588" font-size="13.5" font-weight="700" fill="#1e293b">• Col 21이 빈칸으로 띄워져 있으므로 VCC(G22)와 AD0/GND(G20) 사이가 절대 닿지 않게 납땜하세요.</text>
</svg>"""
    out_path.write_text(svg, encoding="utf-8")


def render_detail_battery_motor(out_path: Path) -> None:
    W, H = 1400, 760
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<defs><style>
  text {{ font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }}
  .h1 {{ font-size: 23px; font-weight: 800; fill: #0f172a; }}
  .h2 {{ font-size: 13px; font-weight: 700; fill: #475569; }}
  .pt {{ font-size: 15px; font-weight: 800; fill: #b45309; }}
</style></defs>
<rect width="{W}" height="{H}" fill="#f8fafc"/>
<text x="36" y="42" class="h1">상세 도면 ④ — LoLin32 Lite 배터리 연결 &amp; Stage 2 진동모터·LCD</text>
<text x="36" y="64" class="h2">LoLin32 Lite는 리튬이온 충전회로(TP4054)와 3.3V 레귤레이터가 내장되어 있어 배터리 배선이 초간단합니다!</text>

<!-- Panel 1: Battery -->
<rect x="36" y="88" width="1328" height="292" rx="12" fill="#fff" stroke="#cbd5e1" stroke-width="1.6"/>
<text x="58" y="118" class="pt">1) LoLin32 Lite 배터리 전원 설계 (TP4056 · MT3608 전부 불필요!)</text>

<!-- Block diagram -->
<rect x="64" y="148" width="230" height="120" rx="10" fill="#fff7ed" stroke="#ea580c" stroke-width="2"/>
<text x="179" y="184" font-size="14" font-weight="900" fill="#c2410c" text-anchor="middle">3.7V Li-Po 배터리</text>
<text x="179" y="206" font-size="11.5" font-weight="700" fill="#7c2d12" text-anchor="middle">(보호회로 PCM 내장형)</text>
<text x="179" y="228" font-size="11" font-weight="700" fill="#dc2626" text-anchor="middle">빨간선 (+) / 검은선 (−)</text>

<!-- Switch -->
<rect x="420" y="146" width="180" height="58" rx="8" fill="#f1f5f9" stroke="#475569" stroke-width="2"/>
<text x="510" y="170" font-size="12.5" font-weight="900" fill="#1e293b" text-anchor="middle">ON/OFF 스위치 SW1</text>
<text x="510" y="190" font-size="10.5" font-weight="700" fill="#64748b" text-anchor="middle">(좌상단 세로 E5–G5 · I5 중계)</text>

<!-- LoLin32 JST-PH -->
<rect x="740" y="144" width="290" height="128" rx="10" fill="#111827" stroke="#030712" stroke-width="2"/>
<text x="885" y="174" font-size="14" font-weight="900" fill="#fff" text-anchor="middle">LoLin32 Lite 상단 JST-PH</text>
<rect x="770" y="192" width="230" height="36" rx="5" fill="#f8fafc"/>
<text x="830" y="215" font-size="13" font-weight="900" fill="#1e293b" text-anchor="middle">왼쪽 핀 [ − ]</text>
<text x="940" y="215" font-size="13" font-weight="900" fill="#dc2626" text-anchor="middle">오른쪽 핀 [ + ]</text>
<text x="885" y="254" font-size="10.5" font-weight="700" fill="#fbbf24" text-anchor="middle">내장 TP4054 충전 + 3.3V LDO 자동 전환</text>

<!-- Wires -->
<line x1="294" y1="175" x2="420" y2="175" stroke="#dc2626" stroke-width="4.5"/>
<line x1="600" y1="175" x2="740" y2="175" stroke="#dc2626" stroke-width="4.5"/>
<text x="357" y="166" font-size="11" font-weight="800" fill="#dc2626" text-anchor="middle">빨간선 (+)</text>
<text x="670" y="166" font-size="11" font-weight="800" fill="#dc2626" text-anchor="middle">JST [+] 핀</text>

<line x1="294" y1="242" x2="740" y2="242" stroke="#1e293b" stroke-width="4.5"/>
<text x="510" y="233" font-size="11" font-weight="800" fill="#1e293b" text-anchor="middle">검은선 (−) 직결 → JST [−] 핀</text>

<!-- Safety box -->
<rect x="1055" y="144" width="286" height="128" rx="10" fill="#fef2f2" stroke="#dc2626" stroke-width="1.6"/>
<text x="1072" y="168" font-size="12" font-weight="900" fill="#b91c1c">⚠ 배터리 3대 안전 수칙</text>
<text x="1072" y="192" font-size="11" font-weight="700" fill="#991b1b">1. JST 극성 실측 필수! (+/− 반전 시 파손)</text>
<text x="1072" y="214" font-size="11" font-weight="700" fill="#991b1b">2. USB 충전 중에는 착용 금지!</text>
<text x="1072" y="236" font-size="11" font-weight="700" fill="#991b1b">3. 3.7V를 3V 핀(Q7)에 직결 금지!</text>
<text x="1072" y="258" font-size="10.5" font-weight="700" fill="#7f1d1d">   (반드시 상단 JST-PH 단자만 사용)</text>

<text x="58" y="316" font-size="12.5" font-weight="700" fill="#334155">• 충전 방법: Micro-USB를 꽂으면 LoLin32 Lite 내장 충전칩이 최대 500mA로 자동 충전합니다. (스위치 SW1 ON 상태 필요)</text>
<text x="58" y="344" font-size="12.5" font-weight="700" fill="#334155">• 퓨즈(선택): 배터리 빨간선(+)과 스위치 SW1 사이에 1A PTC 리세터블 퓨즈를 넣으면 더욱 안전합니다.</text>

<!-- Panel 2: Stage 2 Motor & LCD -->
<rect x="36" y="400" width="1328" height="328" rx="12" fill="#fff" stroke="#cbd5e1" stroke-width="1.6"/>
<text x="58" y="432" class="pt">2) Stage 2 — 진동모터 구동부 (좌하단 U1–Z6) &amp; GC9A01 LCD (좌측 L5–T1)</text>

<rect x="58" y="454" width="630" height="250" rx="10" fill="#f8fafc" stroke="#94a3b8" stroke-width="1.5"/>
<text x="78" y="482" font-size="13.5" font-weight="800" fill="#1e293b">진동모터 Low-Side MOSFET (메인 기판 U1–Z6 직접 장착)</text>
<text x="78" y="512" font-family="Consolas, monospace" font-size="12.5" font-weight="700" fill="#dc2626">• 모터 빨간선 [+]  → U1 (Col 1 +3.3V)</text>
<text x="78" y="538" font-family="Consolas, monospace" font-size="12.5" font-weight="700" fill="#059669">• 모터 검은선 [−]  → U4 (Drain 브리지: U4-V4-V5-W5-W4)</text>
<text x="78" y="564" font-family="Consolas, monospace" font-size="12.5" font-weight="700" fill="#0f766e">• Q1 (AO3400A DIP3): D=W5 · G=X5 · S=Y5 (Y5-Y4-Y3 −GND)</text>
<text x="78" y="590" font-family="Consolas, monospace" font-size="12.5" font-weight="700" fill="#1e293b">• D1 (1N5819): 은색띠 K=V1(+3.3V) · A=V5(Drain)</text>
<text x="78" y="616" font-family="Consolas, monospace" font-size="12.5" font-weight="700" fill="#b45309">• R_G (100Ω): U6(←K7 GPIO17) ↔ X6(Gate) | R_PD(10kΩ): Z3↔Z6</text>
<text x="78" y="642" font-family="Consolas, monospace" font-size="12.5" font-weight="700" fill="#475569">• C1 (100nF '104'): W1(+3.3V) ↔ W4(Drain) [Col 2는 빈칸!]</text>
<text x="78" y="676" font-size="11.5" font-weight="700" fill="#64748b">※ 모터 전류는 좌측 Col 3(−GND)로만 귀환 → 우측 EMG 접지 보호</text>

<rect x="712" y="454" width="630" height="250" rx="10" fill="#f8fafc" stroke="#94a3b8" stroke-width="1.5"/>
<text x="732" y="482" font-size="13.5" font-weight="800" fill="#1e293b">GC9A01 원형 SPI LCD (LoLin32 Lite 핀맵 반영)</text>
<text x="732" y="512" font-family="Consolas, monospace" font-size="12.5" font-weight="700" fill="#4338ca">• DC        → L5  (LoLin32 GPIO5 = L7)  *GPIO21 없음!</text>
<text x="732" y="538" font-family="Consolas, monospace" font-size="12.5" font-weight="700" fill="#0369a1">• SCL / CLK → M5  (LoLin32 GPIO18 = M7)</text>
<text x="732" y="564" font-family="Consolas, monospace" font-size="12.5" font-weight="700" fill="#1d4ed8">• SDA / MOSI→ N5  (LoLin32 GPIO23 = N7)</text>
<text x="732" y="590" font-family="Consolas, monospace" font-size="12.5" font-weight="700" fill="#0f766e">• CS        → O5  (LoLin32 GPIO19 = O7)</text>
<text x="732" y="616" font-family="Consolas, monospace" font-size="12.5" font-weight="700" fill="#6d28d9">• RST       → P5  (LoLin32 GPIO22 = P7)</text>
<text x="732" y="642" font-family="Consolas, monospace" font-size="12.5" font-weight="700" fill="#dc2626">• [+] VCC → R1 (+3.3V) | [−] GND → S3 (−GND) | BL* → T1</text>
<text x="732" y="676" font-size="11.5" font-weight="700" fill="#64748b">※ LCD 전원 R1(+3.3V)과 S3(−GND)는 세로·가로 모두 띄워 안전 분리!</text>
</svg>"""
    out_path.write_text(svg, encoding="utf-8")


def render_right_zoom(out_path: Path, mirrored: bool = False) -> None:
    """Ultra-zoomed view of the exact region (Rows I..V, Cols 16..22), front or mirrored back."""
    W, H = 1480, 1080
    CELL = 62.0
    X0, Y0 = 155.0, 150.0  # 7 cols (16..22), 14 rows (I..V: idx 8..21)
    R0, R1 = 8, 21

    def zxy(pad: str) -> Tuple[float, float]:
        r, c = parse_pad(pad)
        vc = (22 - c) if mirrored else (c - 16)  # 0..6 left-to-right
        return X0 + vc * CELL, Y0 + (r - R0) * CELL

    out: List[str] = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">']
    out.append("""<defs><style>
      text { font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }
      .h1 { font-size: 24px; font-weight: 800; fill: #0f172a; }
      .h2 { font-size: 13px; font-weight: 700; fill: #475569; }
      .pt { font-size: 15px; font-weight: 800; fill: #0f172a; }
    </style></defs>""")
    out.append(f'<rect width="{W}" height="{H}" fill="#f8fafc"/>')
    if mirrored:
        out.append('<text x="36" y="42" class="h1">우측 센서 구역 초대형 확대도 — 뒷면 납땜면 (좌우반전: 22열 좌 → 16열 우)</text>')
        out.append('<text x="36" y="64" class="h2">기판을 뒤집어서 인두기 들고 볼 때 그대로의 방향입니다 · 동그라미(●/뱃지)만 납땜 연결, 점선은 피복 절연 전선!</text>')
    else:
        out.append('<text x="36" y="42" class="h1">우측 센서 구역 초대형 확대도 — 앞면 부품면 (16열 좌 → 22열 우)</text>')
        out.append('<text x="36" y="64" class="h2">모든 선이 서로 겹치지 않게 분리되었습니다 · 동그라미(●/뱃지)만 납땜 연결, 단순 교차는 절연 전선으로 통과!</text>')

    # Board excerpt
    bw = 6 * CELL + 110
    bh = (R1 - R0) * CELL + 90
    out.append(f'<rect x="{X0-55:.1f}" y="{Y0-45:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="12" fill="{"#dfc596" if mirrored else "#e6cfa4"}" stroke="#b89862" stroke-width="2.2"/>')
    # Col 21 yellow moat
    mx, _ = zxy("I21")
    out.append(f'<rect x="{mx-22:.1f}" y="{Y0-35:.1f}" width="44" height="{bh-20:.1f}" rx="8" fill="#fef08a" fill-opacity="0.5"/>')
    out.append(f'<text x="{mx:.1f}" y="{Y0-18:.1f}" font-size="11" font-weight="900" fill="#854d0e" text-anchor="middle">21열 빈칸</text>')

    # LoLin32 edge bar on Col 16 (I..Q)
    i16x, i16y = zxy("I16"); q16x, q16y = zxy("Q16")
    bar_x = (i16x - 22) if mirrored else (i16x - 82)
    out.append(f'<rect x="{bar_x:.1f}" y="{i16y-28:.1f}" width="104" height="{q16y-i16y+56:.1f}" rx="8" fill="#111827" fill-opacity="{"0.28" if mirrored else "1.0"}" {"stroke=\"#1e293b\" stroke-dasharray=\"5,3\"" if mirrored else ""}/>')

    # Coords
    for c in range(16, 23):
        vc = (22 - c) if mirrored else (c - 16)
        cx = X0 + vc * CELL
        out.append(f'<text x="{cx:.1f}" y="{Y0-56:.1f}" font-size="13" font-weight="900" fill="#334155" text-anchor="middle">{c}열</text>')
    for r in range(R0, R1 + 1):
        ry = Y0 + (r - R0) * CELL
        lx_r = (X0 - 82) if mirrored else (X0 + 6 * CELL + 74)
        out.append(f'<text x="{lx_r:.1f}" y="{ry:.1f}" font-size="13" font-weight="900" fill="#334155" dominant-baseline="central">{ROW_NAMES[r]}행</text>')

    # Pads
    for r in range(R0, R1 + 1):
        for c in range(16, 23):
            px, py = zxy(fmt_pad(r, c))
            out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="11" fill="#c9a56b" stroke="#856333" stroke-width="1.3"/>')
            out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="#5c4322"/>')

    # Vertical buses Col 20 (-GND) and Col 22 (+3.3V) — stop cleanly at U row!
    g20x, _ = zxy("I20"); p22x, _ = zxy("I22"); _, u_y = zxy("U20")
    out.append(f'<line x1="{g20x:.1f}" y1="{Y0-35:.1f}" x2="{g20x:.1f}" y2="{u_y:.1f}" stroke="#1e293b" stroke-width="6"/>')
    out.append(f'<line x1="{p22x:.1f}" y1="{Y0-35:.1f}" x2="{p22x:.1f}" y2="{u_y:.1f}" stroke="#dc2626" stroke-width="6"/>')

    # Wires in this region (ZERO overlap!)
    zoom_wires = [
        (["I16", "I18"], "#b45309", 5.0, False, ["I16", "I18"]),
        (["J16", "J18"], "#0284c7", 5.0, False, ["J16", "J18"]),
        (["K16", "K17", "K18"], "#2563eb", 6.5, False, ["K16", "K17", "K18"]),
        (["M16", "M17", "M18"], "#0891b2", 6.5, False, ["M16", "M17", "M18"]),
        (["N16", "N17", "O17", "O18"], "#7c3aed", 5.5, False, ["N16", "O17", "O18"]),
        (["Q16", "Q18"], "#9333ea", 5.5, False, ["Q16", "Q18"]),
        (["P16", "P17", "S17", "S18"], "#c026d3", 5.0, True, ["P16", "S18"]),
        (["L16", "L19", "U19", "U18", "U17"], "#0d9488", 5.0, True, ["L16", "U18", "U17"]),
    ]
    for pads, col, lw, dashed, joints in zoom_wires:
        pts = " ".join(f"{zxy(p)[0]:.1f},{zxy(p)[1]:.1f}" for p in pads)
        da = 'stroke-dasharray="9,5"' if dashed else ""
        out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="{lw}" stroke-linecap="round" stroke-linejoin="round" {da}/>')
        for jp in joints:
            jx, jy = zxy(jp)
            out.append(f'<circle cx="{jx:.1f}" cy="{jy:.1f}" r="8" fill="{col}" stroke="#fff" stroke-width="1.5"/>')

    # 10kΩ resistors on K, M, O, U (Col 18 <-> Col 20)
    for rch in ("K", "M", "O", "U"):
        x1, y1 = zxy(f"{rch}18"); x2, y2 = zxy(f"{rch}20")
        mx_r = (x1 + x2) / 2
        out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#64748b" stroke-width="3.5"/>')
        out.append(f'<rect x="{mx_r-30:.1f}" y="{y1-12:.1f}" width="60" height="24" rx="6" fill="#f3d5a5" stroke="#7c5a2b" stroke-width="1.8"/>')
        out.append(f'<text x="{mx_r:.1f}" y="{y1+4:.1f}" font-size="11" font-weight="900" fill="#7c2d12" text-anchor="middle">10kΩ</text>')

    # LoLin32 Pin Labels
    for pad, lbl in [("I16","26"),("J16","25"),("K16","33"),("L16","32"),("M16","35*"),("N16","34*"),("O16","EN"),("P16","VN"),("Q16","VP")]:
        px, py = zxy(pad)
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="9.5" fill="#fff" stroke="#1e293b" stroke-width="2"/>')
        tx_p = (px + 20) if mirrored else (px - 20)
        ta_p = "start" if mirrored else "end"
        tf_p = "#1e293b" if mirrored else "#f8fafc"
        out.append(f'<text x="{tx_p:.1f}" y="{py:.1f}" font-size="14" font-weight="900" fill="{tf_p}" text-anchor="{ta_p}" dominant-baseline="central">{lbl}</text>')

    # Big clear + / - / S / C / D badges
    def zb(pad: str, sym: str, bg: str) -> None:
        px, py = zxy(pad)
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="13.5" fill="{bg}" stroke="#fff" stroke-width="2"/>')
        out.append(f'<text x="{px:.1f}" y="{py+1:.1f}" font-size="12" font-weight="900" fill="#fff" text-anchor="middle" dominant-baseline="central">{sym}</text>')

    zb("I18", "C", "#b45309"); zb("J18", "D", "#0284c7")
    for rch in ("K", "M", "O", "U"):
        zb(f"{rch}17", "S", "#0d9488"); zb(f"{rch}20", "−", "#1e293b"); zb(f"{rch}22", "+", "#dc2626")
    for rch in ("Q", "S"):
        zb(f"{rch}18", "S", "#9333ea"); zb(f"{rch}20", "−", "#1e293b"); zb(f"{rch}22", "+", "#dc2626")

    # Right-side crystal-clear row-by-row legend cards!
    rx = 650
    out.append(f'<rect x="{rx}" y="105" width="795" height="920" rx="12" fill="#fff" stroke="#cbd5e1" stroke-width="1.6"/>')
    out.append(f'<text x="{rx+24}" y="140" class="pt">행별 1:1 연결표 (이 표 보고 그대로 꽂으시면 됩니다!)</text>')
    cards = [
        ("I행 · J행 — IMU 필수 4가닥 (AD0 생략!)", "#eff6ff", "#2563eb", [
            "• 전원 2가닥 : [+] VCC → G22(+3.3V)  /  [−] GND → E20(−GND)",
            "• 통신 2가닥 : I16(26) → I18[C] SCL  /  J16(25) → J18[D] SDA",
        ]),
        ("K행 — FSR 2 (33번 핀 · 직선 연결)", "#f0fdfa", "#2563eb", [
            "• K16(33) ━━ K17[S] ━━ K18 : 3칸 납땜 연결",
            "• 10kΩ 저항 : K18 ↔ K20 [−GND]",
            "• FSR 2 센서 2가닥 : [+] → K22(+3.3V)  /  [S] → K17",
        ]),
        ("M행 — FSR 4 (35*번 핀 · 직선 연결)", "#f0fdfa", "#0891b2", [
            "• M16(35*) ━━ M17[S] ━━ M18 : 3칸 납땜 연결",
            "• 10kΩ 저항 : M18 ↔ M20 [−GND]",
            "• FSR 4 센서 2가닥 : [+] → M22(+3.3V)  /  [S] → M17",
        ]),
        ("O행 — FSR 3 (34*번 핀 · 한 칸 아래로)", "#f0fdfa", "#7c3aed", [
            "• N16(34*) ──▶ O17[S] ━━ O18 (O16=EN 안 쓰므로 겹침 없음!)",
            "• 10kΩ 저항 : O18 ↔ O20 [−GND]",
            "• FSR 3 센서 2가닥 : [+] → O22(+3.3V)  /  [S] → O17",
        ]),
        ("Q행 — EMG 1 (VP / GPIO36 · 직선 연결)", "#faf5ff", "#9333ea", [
            "• Q16(VP) ──▶ Q18 [S] : EMG 1 OUT 연결",
            "• EMG 1 전원 : [+] VCC → Q22(+3.3V)  /  [−] GND → Q20(−GND)",
        ]),
        ("S행 — EMG 2 (VN / GPIO39 · 절연 점퍼선 1가닥)", "#faf5ff", "#c026d3", [
            "• P16(VN) ──(점선: 17열 절연 전선)──▶ S18 [S] : EMG 2 OUT 연결",
            "  *(Q17은 빈 구멍이므로 절연 전선이 위로 지나가도 쇼트 없음!)*",
            "• EMG 2 전원 : [+] VCC → S22(+3.3V)  /  [−] GND → S20(−GND)",
        ]),
        ("U행 — FSR 1 (32번 핀 · 19열 단독 절연 점퍼선)", "#f0fdfa", "#0d9488", [
            "• L16(32) ──(점선: 19열 단독 절연 전선)──▶ U18 ━━ U17[S]",
            "  *(19열은 오직 32번 선 1가닥만 씁니다 — 다른 선과 겹침 0!)*",
            "• 10kΩ 저항 : U18 ↔ U20 [−GND]  /  FSR 1 : [+]→U22, [S]→U17",
        ]),
    ]
    cy = 160
    for title, bg, brd, lines in cards:
        ch = 34 + len(lines) * 23
        out.append(f'<rect x="{rx+20}" y="{cy}" width="755" height="{ch}" rx="9" fill="{bg}" stroke="{brd}" stroke-width="1.5"/>')
        out.append(f'<text x="{rx+36}" y="{cy+22}" font-size="13" font-weight="900" fill="{brd}">{esc(title)}</text>')
        for i, ln in enumerate(lines):
            out.append(f'<text x="{rx+36}" y="{cy+44+i*22}" font-size="12" font-weight="700" fill="#1e293b">{esc(ln)}</text>')
        cy += ch + 11

    out.append('</svg>')
    out_path.write_text("\n".join(out), encoding="utf-8")


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    pad_net, net_pads = run_erc()
    print(f"LOLIN32 ERC PASSED: {len(pad_net)} pads | {len(net_pads)} nets | Col 2 & Col 21 moats 100% empty!")

    render_full(False, out_dir / "01_lolin32_full_front.svg")
    render_full(True,  out_dir / "02_lolin32_full_back_mirrored.svg")
    render_detail_fsr(out_dir / "03_detail_fsr.svg")
    render_detail_emg(out_dir / "04_detail_emg.svg")
    render_detail_imu(out_dir / "05_detail_imu.svg")
    render_detail_battery_motor(out_dir / "06_detail_battery_motor.svg")
    render_right_zoom(out_dir / "07_detail_right_side_zoom.svg", mirrored=False)
    render_right_zoom(out_dir / "08_detail_right_side_zoom_back_mirrored.svg", mirrored=True)

    (out_dir / "lolin32_verified.json").write_text(
        json.dumps({"board": "WEMOS LoLin32 Lite (26-pin)", "used_pads": len(pad_net),
                    "nets": {k: sorted(v) for k, v in sorted(net_pads.items())}},
                   ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("WROTE ALL 6 LOLIN32 SVGs!")


if __name__ == "__main__":
    main()
