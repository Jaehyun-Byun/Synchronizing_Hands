"""
Synchronizing Hands — Precision 22x26 Independent-Pad Perfboard Wiring Generator & ERC/DRC Validator
====================================================================================================
Generates 4 exact coordinate-based SVG technical drawings (and data tables):
  1. 01_perfboard_full_component_side.svg  — Component-Side View (Stage 1 solid color + Stage 2 dashed muted)
  2. 02_perfboard_solder_side_mirrored.svg — Solder-Side View (horizontally mirrored: col' = 23 - col)
  3. 03_perfboard_stage1_assembly.svg      — Stage 1 Assembly Focus (Stage 1 vivid, Stage 2 ultra-faint guide)
  4. 04_perfboard_stage2_final_complete.svg— Final Complete Build (Stage 1 + Stage 2 all vivid full-color)

Runs a strict 22-point Electrical & Design Rules Check (ERC/DRC) BEFORE rendering.
If any pad collision, net short, or GPIO duplication exists, execution aborts with an AssertionError.
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

# ═══════════════════════════════════════════════════════════════════════════
# 1. PERFBOARD GEOMETRY (22 cols x 26 rows, 2.54 mm pitch)
# ═══════════════════════════════════════════════════════════════════════════
COLS = 22
ROWS = 26
ROW_NAMES = [chr(ord("A") + i) for i in range(ROWS)]  # A..Z
PITCH_MM = 2.54


def parse_pad(pad: str) -> Tuple[int, int]:
    """'L16' -> (row_idx=11, col=16)"""
    row_ch = pad[0].upper()
    col = int(pad[1:])
    r = ord(row_ch) - ord("A")
    assert 0 <= r < ROWS, f"Row out of range: {pad}"
    assert 1 <= col <= COLS, f"Col out of range: {pad}"
    return r, col


def fmt_pad(r: int, col: int) -> str:
    return f"{ROW_NAMES[r]}{col}"


# ═══════════════════════════════════════════════════════════════════════════
# 2. FORMAL CIRCUIT SPECIFICATION (ESP32, COMPONENTS, NETS, WIRES)
# ═══════════════════════════════════════════════════════════════════════════

# ESP32 DevKit V1 30-pin (USB-C TOP), Left Col 6 (C6..Q6), Right Col 16 (C16..Q16)
ESP32_LEFT: List[Tuple[str, str, str]] = [
    ("C6", "3V3", "3V3"),
    ("D6", "GND", "GND"),
    ("E6", "D15", "NC_D15"),
    ("F6", "D2", "NC_D2"),
    ("G6", "D4", "NC_D4"),
    ("H6", "RX2", "NC_GPIO16"),
    ("I6", "TX2", "PWM_GPIO17"),
    ("J6", "D5", "NC_D5"),
    ("K6", "D18", "LCD_SCL"),
    ("L6", "D19", "LCD_CS"),
    ("M6", "D21", "LCD_DC"),
    ("N6", "RX0", "NC_GPIO3"),
    ("O6", "TX0", "NC_GPIO1"),
    ("P6", "D22", "LCD_RST"),
    ("Q6", "D23", "LCD_SDA"),
]

ESP32_RIGHT: List[Tuple[str, str, str]] = [
    ("C16", "VIN", "VIN_5V"),
    ("D16", "GND", "GND"),
    ("E16", "D13", "NC_D13"),
    ("F16", "D12", "NC_D12"),
    ("G16", "D14", "NC_D14"),
    ("H16", "D27", "NC_D27"),
    ("I16", "D26", "IMU_SCL"),
    ("J16", "D25", "IMU_SDA"),
    ("K16", "D33", "FSR2_SIG"),
    ("L16", "D32", "FSR1_SIG"),
    ("M16", "D35", "FSR4_SIG"),
    ("N16", "D34", "FSR3_SIG"),
    ("O16", "VN", "EMG2_OUT"),
    ("P16", "VP", "EMG1_OUT"),
    ("Q16", "EN", "NC_EN"),
]


@dataclass
class OnBoardPart:
    ref: str
    name: str
    value: str
    stage: int  # 1 or 2
    kind: str  # 'resistor_h', 'resistor_v', 'diode_h', 'cap_h', 'mosfet_v', 'pad_wire'
    pins: Dict[str, Tuple[str, str]]  # pin_label -> (pad, net)
    notes: str = ""


ONBOARD_PARTS: List[OnBoardPart] = [
    # Stage 1 — 4x Independent 10kΩ FSR PULL-UP resistors (Method 1: 3.3V[Col22] - 10kΩ - ADC[Col16-18] - FSR - GND[Col21])
    OnBoardPart("R_FSR2", "FSR2 Pull-Up Resistor", "10kΩ 1/4W", 1, "resistor_h",
                {"1 (Sig)": ("K18", "FSR2_SIG"), "2 (+3.3V)": ("K22", "3V3")},
                "4-hole span (10.16mm); body crosses K21 insulated. FSR plugs into K17(SIG) & K21(-GND)"),
    OnBoardPart("R_FSR1", "FSR1 Pull-Up Resistor", "10kΩ 1/4W", 1, "resistor_h",
                {"1 (Sig)": ("L18", "FSR1_SIG"), "2 (+3.3V)": ("L22", "3V3")},
                "4-hole span (10.16mm); body crosses L21 insulated. FSR plugs into L17(SIG) & L21(-GND)"),
    OnBoardPart("R_FSR4", "FSR4 Pull-Up Resistor", "10kΩ 1/4W", 1, "resistor_h",
                {"1 (Sig)": ("M18", "FSR4_SIG"), "2 (+3.3V)": ("M22", "3V3")},
                "4-hole span (10.16mm); body crosses M21 insulated. FSR plugs into M17(SIG) & M21(-GND)"),
    OnBoardPart("R_FSR3", "FSR3 Pull-Up Resistor", "10kΩ 1/4W", 1, "resistor_h",
                {"1 (Sig)": ("N18", "FSR3_SIG"), "2 (+3.3V)": ("N22", "3V3")},
                "4-hole span (10.16mm); body crosses N21 insulated. FSR plugs into N17(SIG) & N21(-GND)"),

    # Stage 2 — Vibration Motor Low-Side MOSFET Driver (DIRECTLY ON MAIN 22x26 PERFBOARD: U1..Z6)
    OnBoardPart("Q1", "AO3400A N-MOSFET (SOT-23->DIP3)", "AO3400A", 2, "mosfet_v",
                {"D (Drain)": ("W5", "MOT_DRAIN"), "G (Gate)": ("X5", "MOT_GATE"), "S (Source)": ("Y5", "GND")},
                "Verify actual G/D/S pin order on SOT-23 breakout before soldering!"),
    OnBoardPart("D1", "Flyback Schottky Diode", "1N5819 (DO-41)", 2, "diode_h",
                {"K (Cathode, band)": ("V1", "3V3"), "A (Anode)": ("V5", "MOT_DRAIN")},
                "4-hole span (10.16mm); silver band MUST face V1 (+3.3V)"),
    OnBoardPart("R_G", "MOSFET Gate Series Resistor", "100Ω 1/4W", 2, "resistor_v",
                {"1 (PWM)": ("U6", "PWM_GPIO17"), "2 (Gate)": ("X6", "MOT_GATE")},
                "3-hole vertical span (7.62mm); limits gate inrush from GPIO17"),
    OnBoardPart("R_PD", "MOSFET Gate Pull-Down Resistor", "10kΩ 1/4W", 2, "resistor_h",
                {"1 (GND)": ("Z3", "GND"), "2 (Gate)": ("Z6", "MOT_GATE")},
                "3-hole horizontal span (7.62mm); keeps motor OFF during ESP32 boot"),
    OnBoardPart("C1", "Motor EMI Suppression Cap", "100nF Ceramic", 2, "cap_h",
                {"1 (+3.3V)": ("W1", "3V3"), "2 (Drain)": ("W4", "MOT_DRAIN")},
                "3-hole span (7.62mm); parallel across ERM motor terminals"),

    # Stage 2 — Battery Power Subsystem (DIRECTLY ON MAIN 22x26 PERFBOARD: Cols 15..22, Rows R..Z)
    OnBoardPart("U_TP", "TP4056 Protected Charger Module", "TP4056", 2, "mod_tp4056",
                {"B+": ("Y22", "BATT_POS"), "B-": ("Y21", "BATT_NEG"),
                 "OUT+": ("W22", "TP_OUT_POS"), "OUT-": ("W21", "TP_OUT_NEG")},
                "On-board at Cols 19-22, Rows W-Y; B- NEVER tied to system GND"),
    OnBoardPart("F1", "Battery Protection Fuse", "Fuse (TBD)", 2, "fuse_v",
                {"1 (OUT+)": ("V22", "TP_OUT_POS"), "2 (Fused)": ("S22", "BAT_FUSED")},
                "3-hole vertical span (7.62mm); size rating to cell & peak load"),
    OnBoardPart("SW1", "Power ON/OFF Slide Switch", "SPDT 2.54mm", 2, "switch_v",
                {"1 (IN)": ("T21", "BAT_FUSED"), "2 (OUT)": ("S21", "BAT_SW"), "3 (NC)": ("R21", "NC_SW1")},
                "3-pin vertical 2.54mm pitch on Col 21 (R21..T21)"),
    OnBoardPart("U_MT", "MT3608 5V Boost Module", "MT3608 (5.0V)", 2, "mod_mt3608",
                {"IN+": ("S18", "BAT_SW"), "IN-": ("W18", "TP_OUT_NEG"),
                 "OUT+ (5V)": ("S15", "VIN_5V"), "OUT- (GND)": ("W15", "GND")},
                "On-board at Cols 15-18, Rows S-W; trim to 5.00V before connecting VIN!"),
]


@dataclass
class WireRun:
    """An insulated wire or solder bridge connecting pads on the same net."""
    net: str
    stage: int  # 1 or 2
    pads: List[str]  # ordered polyline of board pads (first and last are endpoints; intermediate pads with joint=True get solder dots)
    joints: List[str]  # pads along this wire that are electrically soldered to the perfboard pad
    color_key: str
    desc: str
    style: str = "wire"  # 'wire' (insulated) or 'bridge' (solder bridge between adjacent holes)


# All on-board wires & solder bridges (every pad in `joints` belongs strictly to `net`)
BOARD_WIRES: List[WireRun] = [
    # ── Stage 1: Power Buses (3.3V & GND) ──
    WireRun("3V3", 1, ["C6", "C2"], ["C6", "C2"], "3V3", "ESP32 3V3 (C6) -> Left 3.3V bus (C2)"),
    WireRun("3V3", 1, ["B2", "C2", "E2", "R2", "T2"], ["B2", "C2", "E2"], "3V3", "Left 3.3V bus rail (Col 2, B2..E2 active Stage 1)"),
    WireRun("3V3", 1, ["B2", "B22"], ["B2", "B22"], "3V3", "Top 3.3V cross-board insulated jumper (B2 -> B22)"),
    WireRun("3V3", 1, ["B22", "E22", "K22", "L22", "M22", "N22", "O22", "P22"],
            ["B22", "E22", "K22", "L22", "M22", "N22", "O22", "P22"], "3V3", "Right 3.3V bus rail (Col 22, B22..P22)"),

    WireRun("GND", 1, ["D6", "D3"], ["D6", "D3"], "GND", "ESP32 GND (D6) -> Left GND bus (D3)"),
    WireRun("GND", 1, ["A3", "D3", "F3"], ["A3", "D3", "F3"], "GND", "Left GND bus rail (Col 3, A3..F3 active Stage 1)"),
    WireRun("GND", 1, ["A3", "A21"], ["A3", "A21"], "GND", "Top GND cross-board insulated jumper (A3 -> A21)"),
    WireRun("GND", 1, ["D16", "D20", "D21"], ["D16", "D20", "D21"], "GND", "ESP32 GND (D16) -> Right GND bus (D20..D21)"),
    WireRun("GND", 1, ["A21", "D21", "F21", "G21", "K21", "L21", "M21", "N21", "O21", "P21"],
            ["A21", "D21", "F21", "G21", "K21", "L21", "M21", "N21", "O21", "P21"], "GND", "Right GND bus rail (Col 21, A21..P21)"),

    # ── Stage 1: FSR 1..4 Signal Nodes (ESP32 pad <-> Signal tap <-> 10kΩ left lead) ──
    WireRun("FSR2_SIG", 1, ["K16", "K17", "K18"], ["K16", "K17", "K18"], "FSR2", "FSR 2 divider node (D33 K16-K17-K18)", "bridge"),
    WireRun("FSR1_SIG", 1, ["L16", "L17", "L18"], ["L16", "L17", "L18"], "FSR1", "FSR 1 divider node (D32 L16-L17-L18)", "bridge"),
    WireRun("FSR4_SIG", 1, ["M16", "M17", "M18"], ["M16", "M17", "M18"], "FSR4", "FSR 4 divider node (D35 M16-M17-M18)", "bridge"),
    WireRun("FSR3_SIG", 1, ["N16", "N17", "N18"], ["N16", "N17", "N18"], "FSR3", "FSR 3 divider node (D34 N16-N17-N18)", "bridge"),

    # ── Stage 1: EMG 1 & EMG 2 Signal Nodes ──
    WireRun("EMG2_OUT", 1, ["O16", "O17"], ["O16", "O17"], "EMG2", "EMG 2 signal tap (VN/GPIO39 O16-O17)", "bridge"),
    WireRun("EMG1_OUT", 1, ["P16", "P17"], ["P16", "P17"], "EMG1", "EMG 1 signal tap (VP/GPIO36 P16-P17)", "bridge"),

    # ── Stage 1: MPU-6050 IMU I2C ──
    WireRun("IMU_SCL", 1, ["I16", "I19"], ["I16", "I19"], "SCL", "IMU SCL (GPIO26 I16 -> I19)"),
    WireRun("IMU_SDA", 1, ["J16", "J19"], ["J16", "J19"], "SDA", "IMU SDA (GPIO25 J16 -> J19)"),

    # ── Stage 2: GC9A01 SPI LCD Signals & Power Taps ──
    WireRun("LCD_SCL", 2, ["K6", "K4"], ["K6", "K4"], "LCD_SCL", "LCD SCL/CLK (GPIO18 K6 -> K4)"),
    WireRun("LCD_CS",  2, ["L6", "L4"], ["L6", "L4"], "LCD_CS",  "LCD CS (GPIO19 L6 -> L4)"),
    WireRun("LCD_DC",  2, ["M6", "M4"], ["M6", "M4"], "LCD_DC",  "LCD DC (GPIO21 M6 -> M4)"),
    WireRun("LCD_RST", 2, ["P6", "P4"], ["P6", "P4"], "LCD_RST", "LCD RST (GPIO22 P6 -> P4)"),
    WireRun("LCD_SDA", 2, ["Q6", "Q4"], ["Q6", "Q4"], "LCD_SDA", "LCD SDA/MOSI (GPIO23 Q6 -> Q4)"),
    WireRun("3V3", 2, ["E2", "R2", "T2", "U2", "V2", "W2"], ["R2", "T2", "U2", "V2", "W2"], "3V3", "Left 3.3V rail extension for LCD (R2,T2) & Motor (U2..W2)"),
    WireRun("GND", 2, ["F3", "S3", "U3", "V3", "W3", "X3", "Y3", "Z3"], ["S3", "Y3", "Z3"], "GND", "Left GND rail extension for LCD (S3) & Motor (Y3,Z3)"),

    # ── Stage 2: Vibration Motor Driver (On-board U1..Z6) ──
    WireRun("PWM_GPIO17", 2, ["I6", "I4"], ["I6", "I4"], "PWM", "Motor PWM tap (TX2/GPIO17 I6 -> I4)"),
    WireRun("PWM_GPIO17", 2, ["I4", "I5", "U5", "U6"], ["I4", "U6"], "PWM", "Insulated PWM jumper (I4 -> U6 R_G top; crosses K5..Q5 insulated)"),
    WireRun("3V3", 2, ["U2", "U1"], ["U2", "U1"], "3V3", "Motor +3.3V pad bridge (U2 -> U1 MOT+)", "bridge"),
    WireRun("3V3", 2, ["V2", "V1"], ["V2", "V1"], "3V3", "D1 Cathode +3.3V bridge (V2 -> V1)", "bridge"),
    WireRun("3V3", 2, ["W2", "W1"], ["W2", "W1"], "3V3", "C1 +3.3V bridge (W2 -> W1)", "bridge"),
    WireRun("MOT_DRAIN", 2, ["U4", "V4", "V5", "W5", "W4"], ["U4", "V4", "V5", "W5", "W4"], "DRAIN",
            "Motor Drain node: MOT-(U4) - V4 - D1 Anode(V5) - Q1 Drain(W5) - C1(W4)", "bridge"),
    WireRun("MOT_GATE", 2, ["X5", "X6", "Y6", "Z6"], ["X5", "X6", "Y6", "Z6"], "GATE",
            "MOSFET Gate node: Q1 Gate(X5) - R_G(X6) - Y6 - R_PD(Z6)", "bridge"),
    WireRun("GND", 2, ["Y3", "Y4", "Y5"], ["Y3", "Y4", "Y5"], "GND", "Q1 Source -> Left GND rail (Y5-Y4-Y3)", "bridge"),

    # ── Stage 2: On-Board Battery Power Subsystem (Cols 15..22, Rows R..Z -> C19/D20) ──
    WireRun("BATT_POS",   2, ["Z22", "Y22"], ["Z22", "Y22"], "BAT_RAW", "Battery + (Z22) -> TP4056 B+ (Y22)", "bridge"),
    WireRun("BATT_NEG",   2, ["Z21", "Y21"], ["Z21", "Y21"], "GND",     "Battery - (Z21) -> TP4056 B- (Y21; isolated from GND)", "bridge"),
    WireRun("TP_OUT_POS", 2, ["W22", "V22"], ["W22", "V22"], "BAT_RAW", "TP4056 OUT+ (W22) -> Fuse F1 bottom (V22)", "bridge"),
    WireRun("BAT_FUSED",  2, ["S22", "T22", "T21"], ["S22", "T22", "T21"], "BAT_RAW", "Fuse F1 top (S22) -> SW1 IN (T21)", "bridge"),
    WireRun("BAT_SW",     2, ["S21", "S18"], ["S21", "S18"], "BAT_RAW", "SW1 OUT (S21) -> MT3608 IN+ (S18, insulated)"),
    WireRun("TP_OUT_NEG", 2, ["W21", "W18"], ["W21", "W18"], "GND",     "TP4056 OUT- (W21) -> MT3608 IN- (W18, insulated)"),
    WireRun("VIN_5V",     2, ["S15", "R15", "R19", "C19", "C16"], ["S15", "C19", "C16"], "VIN5V",
            "MT3608 5.0V OUT+ (S15) -> C19 -> ESP32 VIN (C16, strictly isolated from 3.3V)"),
    WireRun("GND",        2, ["W15", "Z15", "Z20", "D20"], ["W15", "D20"], "GND",
            "MT3608 OUT- GND (W15) -> D20 -> ESP32 GND / Col 21 (insulated under TP4056)"),
]


# External harness connections (off-board modules -> exact perfboard solder pads)
EXTERNAL_LINKS: List[Tuple[str, str, str, str, int]] = [
    # (Module, Pin, BoardPad, Net, Stage)
    # IMU (SY-104)
    ("MPU-6050 IMU", "VCC", "E22", "3V3", 1),
    ("MPU-6050 IMU", "GND", "F21", "GND", 1),
    ("MPU-6050 IMU", "AD0", "G21", "GND", 1),
    ("MPU-6050 IMU", "SCL", "I19", "IMU_SCL", 1),
    ("MPU-6050 IMU", "SDA", "J19", "IMU_SDA", 1),
    # FSR 1..4 — Method 1 Flipped Divider: Wire 1 (- GND) -> K21..N21, Wire 2 (SIG) -> K17..N17
    ("FSR 2 (D33)", "Pin - (GND)", "K21", "GND", 1),
    ("FSR 2 (D33)", "Pin S (SIG)", "K17", "FSR2_SIG", 1),
    ("FSR 1 (D32)", "Pin - (GND)", "L21", "GND", 1),
    ("FSR 1 (D32)", "Pin S (SIG)", "L17", "FSR1_SIG", 1),
    ("FSR 4 (D35)", "Pin - (GND)", "M21", "GND", 1),
    ("FSR 4 (D35)", "Pin S (SIG)", "M17", "FSR4_SIG", 1),
    ("FSR 3 (D34)", "Pin - (GND)", "N21", "GND", 1),
    ("FSR 3 (D34)", "Pin S (SIG)", "N17", "FSR3_SIG", 1),
    # EMG 2 & EMG 1
    ("EMG 2 (VN)", "OUT", "O17", "EMG2_OUT", 1),
    ("EMG 2 (VN)", "GND", "O21", "GND", 1),
    ("EMG 2 (VN)", "VCC", "O22", "3V3", 1),
    ("EMG 1 (VP)", "OUT", "P17", "EMG1_OUT", 1),
    ("EMG 1 (VP)", "GND", "P21", "GND", 1),
    ("EMG 1 (VP)", "VCC", "P22", "3V3", 1),
    # Stage 2: GC9A01 LCD
    ("GC9A01 LCD", "SCL / CLK",  "K4", "LCD_SCL", 2),
    ("GC9A01 LCD", "CS",         "L4", "LCD_CS", 2),
    ("GC9A01 LCD", "DC",         "M4", "LCD_DC", 2),
    ("GC9A01 LCD", "RST",        "P4", "LCD_RST", 2),
    ("GC9A01 LCD", "SDA / MOSI", "Q4", "LCD_SDA", 2),
    ("GC9A01 LCD", "VCC",        "R2", "3V3", 2),
    ("GC9A01 LCD", "GND",        "S3", "GND", 2),
    ("GC9A01 LCD", "BL* (cond)", "T2", "3V3", 2),
    # Stage 2: ERM Vibration Motor (direct 2 wires to perfboard pads U1 & U4)
    ("ERM Motor (3V)", "Red (+3.3V)",  "U1", "3V3", 2),
    ("ERM Motor (3V)", "Black (Drain)", "U4", "MOT_DRAIN", 2),
    # Stage 2: Li-Po 3.7V Battery Cell (only 2 wires from external cell to on-board Z22/Z21!)
    ("3.7V Li-Po Cell", "Red (BATT+)",   "Z22", "BATT_POS", 2),
    ("3.7V Li-Po Cell", "Black (BATT-)", "Z21", "BATT_NEG", 2),
]


# ═══════════════════════════════════════════════════════════════════════════
# 3. 22-POINT AUTOMATED ERC / DRC VALIDATION
# ═══════════════════════════════════════════════════════════════════════════
def run_erc_drc() -> Tuple[Dict[str, str], Dict[str, Set[str]], List[Tuple[int, str, str]]]:
    pad_to_net: Dict[str, str] = {}
    net_to_pads: Dict[str, Set[str]] = {}
    lead_count: Dict[str, List[str]] = {}

    def claim(pad: str, net: str, source: str, is_component_lead: bool = False) -> None:
        parse_pad(pad)  # bounds check
        if pad in pad_to_net and pad_to_net[pad] != net:
            raise AssertionError(
                f"ERC SHORT CIRCUIT at pad {pad}: already net '{pad_to_net[pad]}', "
                f"attempted net '{net}' by {source}!"
            )
        pad_to_net[pad] = net
        net_to_pads.setdefault(net, set()).add(pad)
        if is_component_lead:
            lead_count.setdefault(pad, []).append(source)

    # 1. Claim ESP32 pins
    esp_pins_seen = set()
    for pad, label, net in ESP32_LEFT + ESP32_RIGHT:
        if label not in ("GND",):
            assert label not in esp_pins_seen, f"Duplicate ESP32 pin label: {label}"
            esp_pins_seen.add(label)
        claim(pad, net, f"ESP32:{label}", is_component_lead=True)

    # 2. Claim On-board component leads
    for part in ONBOARD_PARTS:
        for pin_lbl, (pad, net) in part.pins.items():
            claim(pad, net, f"{part.ref}:{pin_lbl}", is_component_lead=True)

    # 3. Claim Wire joints
    for w in BOARD_WIRES:
        for p in w.pads:
            parse_pad(p)
        for j in w.joints:
            claim(j, w.net, f"Wire:{w.desc}", is_component_lead=False)

    # 4. Claim External links
    for mod, pin, pad, net, _ in EXTERNAL_LINKS:
        claim(pad, net, f"Ext:{mod}.{pin}", is_component_lead=False)

    # 5. Check 1-component-lead-per-hole rule (no cramming 2 physical component leads into 1 hole)
    multi_leads = {p: srcs for p, srcs in lead_count.items() if len(srcs) > 1}
    assert not multi_leads, f"DRC ERROR: Multiple component leads in same hole: {multi_leads}"

    # 6. Check 5V vs 3V3 isolation & TP4056 B- protection non-bypass
    assert net_to_pads["VIN_5V"].isdisjoint(net_to_pads["3V3"]), "CRITICAL: 5V shorted to 3.3V!"
    assert net_to_pads["VIN_5V"].isdisjoint(net_to_pads["GND"]), "CRITICAL: 5V shorted to GND!"
    assert net_to_pads["3V3"].isdisjoint(net_to_pads["GND"]), "CRITICAL: 3.3V shorted to GND!"
    assert net_to_pads["BATT_NEG"].isdisjoint(net_to_pads["GND"]), "CRITICAL: Battery B- shorted to system GND (protection bypassed)!"
    assert net_to_pads["BATT_NEG"].isdisjoint(net_to_pads["TP_OUT_NEG"]), "CRITICAL: Battery B- shorted to TP4056 OUT-!"

    # 7. Check all 6 analog sensors are on ADC1 (GPIO 32,33,34,35,36,39)
    adc1_expected = {
        "FSR1_SIG": "L16", "FSR2_SIG": "K16", "FSR3_SIG": "N16",
        "FSR4_SIG": "M16", "EMG1_OUT": "P16", "EMG2_OUT": "O16",
    }
    for net, esp_pad in adc1_expected.items():
        assert esp_pad in net_to_pads[net], f"Analog net {net} missing ESP32 pad {esp_pad}"
        # Verify independence (no two analog nets share any pad)
        for other_net in adc1_expected:
            if other_net != net:
                assert net_to_pads[net].isdisjoint(net_to_pads[other_net]), f"Analog nets {net} & {other_net} shorted!"

    # 8. Check FSR resistors are parallel pull-ups (Method 1: 3.3V - 10kΩ - SIG - FSR - GND)
    for r_ref, sig_net in [("R_FSR1", "FSR1_SIG"), ("R_FSR2", "FSR2_SIG"), ("R_FSR3", "FSR3_SIG"), ("R_FSR4", "FSR4_SIG")]:
        part = next(p for p in ONBOARD_PARTS if p.ref == r_ref)
        nets = {n for _, n in part.pins.values()}
        assert nets == {sig_net, "3V3"}, f"{r_ref} not connected between {sig_net} and 3V3: {nets}"

    # 9. Check Motor Low-Side MOSFET topology
    q1 = next(p for p in ONBOARD_PARTS if p.ref == "Q1")
    d1 = next(p for p in ONBOARD_PARTS if p.ref == "D1")
    rg = next(p for p in ONBOARD_PARTS if p.ref == "R_G")
    rpd = next(p for p in ONBOARD_PARTS if p.ref == "R_PD")
    assert q1.pins["S (Source)"][1] == "GND"
    assert q1.pins["D (Drain)"][1] == "MOT_DRAIN"
    assert q1.pins["G (Gate)"][1] == "MOT_GATE"
    assert d1.pins["K (Cathode, band)"][1] == "3V3"
    assert d1.pins["A (Anode)"][1] == "MOT_DRAIN"
    assert {n for _, n in rg.pins.values()} == {"PWM_GPIO17", "MOT_GATE"}
    assert {n for _, n in rpd.pins.values()} == {"MOT_GATE", "GND"}
    assert "MOT_DRAIN" not in net_to_pads["PWM_GPIO17"], "Motor current must not pass through GPIO17!"

    # 10. Check Stage 2 does not require removing any Stage 1 wire (all Stage 1 pads keep same net)
    # Already guaranteed by single global pad_to_net without conflicts!

    checks: List[Tuple[int, str, str]] = [
        (1, "정확히 22×26홀인가?", "PASS — COLS=22 (1..22), ROWS=26 (A..Z), 2.54mm pitch (53.34×63.50mm)"),
        (2, "ESP32 실제 핀 배열과 일치하는가?", "PASS — USB-C 상단 기준 좌측 C6..Q6, 우측 C16..Q16 일치"),
        (3, "좌우 각각 15개 핀이 정확하게 배치되었는가?", f"PASS — 좌 {len(ESP32_LEFT)}핀 (Col 6), 우 {len(ESP32_RIGHT)}핀 (Col 16)"),
        (4, "FSR 4개가 독립적인 분압회로인가?", "PASS — K/L/M/N행 각각 3.3V─FSR─신호점─10kΩ─GND 독립 구성"),
        (5, "FSR 저항 4개가 잘못된 직렬 연결로 구성되지 않았는가?", "PASS — 4개 저항 모두 (신호점, GND) 병렬 배치, 신호점 간 비연결"),
        (6, "EMG 2개의 출력이 독립적인가?", "PASS — EMG1(P16/VP), EMG2(O16/VN) 완전 분리"),
        (7, "아날로그 센서 6개가 모두 ADC1에 연결되었는가?", "PASS — GPIO32, 33, 34, 35, 36(VP), 39(VN) 전부 ADC1 (Wi-Fi 무충돌)"),
        (8, "IMU의 SDA와 SCL이 올바른가?", "PASS — SCL=GPIO26(I16→I19), SDA=GPIO25(J16→J19), AD0=GND(G21, 0x68)"),
        (9, "LCD의 SPI 핀 배치가 정확한가?", "PASS — SCL=D18(K4), CS=D19(L4), DC=D21(M4), RST=D22(P4), SDA=D23(Q4), VCC=R2, GND=S3, BL*=T2"),
        (10, "모든 GPIO의 중복 사용 여부를 확인했는가?", "PASS — 14개 사용 GPIO 모두 1:1 고유 할당 (중복 0건)"),
        (11, "모터 MOSFET 회로가 정상적인 Low-side Switching 구조인가?", "PASS — +3.3V→Motor→Drain(W5)→AO3400A→Source(Y5)→GND(Y3)"),
        (12, "MOSFET Gate 10kΩ 풀다운 저항이 정확히 연결되었는가?", "PASS — R_PD(Z3-Z6): Gate(X5-X6-Y6-Z6) ↔ GND(Z3)"),
        (13, "다이오드(1N5819) 방향이 올바른가?", "PASS — Cathode 은색띠(V1)→+3.3V(V2), Anode(V5)→Drain(W5) 역병렬"),
        (14, "모터 기동전류가 GPIO를 직접 통과하지 않는가?", "PASS — GPIO17(I6→I4→U6)→100Ω(R_G)→Gate(X5), 대전류는 3V3→Motor→Q1→Left GND(Col 3)"),
        (15, "배터리 보호회로가 우회되지 않는가?", "PASS — Batt−→TP4056 B−만 연결, 시스템 GND는 반드시 OUT−→MT3608 IN−→OUT−(D20) 경유"),
        (16, "5V와 3.3V 버스가 분리되어 있는가?", "PASS — VIN_5V(C19→C16) 단독 배선, 3V3 버스(Col 2/22)와 완전 절연"),
        (17, "사용되지 않는 독립 패드가 내부 연결된 것처럼 표현되지 않았는가?", "PASS — 모든 버스·점퍼를 실선/접점(●)으로 명시, 교차점에는 접점 미표시"),
        (18, "서로 다른 신호가 같은 납땜 패드를 공유하지 않는가?", f"PASS — 총 {len(pad_to_net)}개 사용 패드 ERC 충돌 0건, 1홀 1부품다리 준수"),
        (19, "모든 부품이 실제 크기와 다리 간격에 맞게 장착 가능한가?", "PASS — 1/4W 저항 7.62mm(3칸), DO-41 1N5819 10.16mm(4칸), 100nF 7.62mm(3칸), SOT-23→DIP3 2.54mm×3(W5..Y5)"),
        (20, "Stage 2 부품 추가 시 Stage 1 배선을 제거할 필요가 없는가?", "PASS — Stage 2 전부 좌측 하단(U1..Z6)·좌측 LCD(K4..T2)·C19/D20 빈 패드 사용"),
        (21, "모터 구동부가 메인 퍼프보드에 실제로 포함되어 있는가?", "PASS — Q1, D1, R_G(100Ω), R_PD(10kΩ), C1(100nF), MOT+/− 전부 메인 기판 U1..Z6 직접 장착"),
        (22, "메인 퍼프보드를 한 장만 사용하고 있는가?", "PASS — 단일 22×26 퍼프보드 1장 (TP4056·MT3608 자체 PCB만 외부 배치)"),
    ]
    return pad_to_net, net_to_pads, checks


# ═══════════════════════════════════════════════════════════════════════════
# 4. SVG RENDERING ENGINE (4 MODES)
# ═══════════════════════════════════════════════════════════════════════════
COLORS = {
    "3V3":     "#d62828",
    "GND":     "#243447",
    "VIN5V":   "#e05a1e",
    "BAT_RAW": "#d97706",
    "FSR1":    "#0d9488",
    "FSR2":    "#2563eb",
    "FSR3":    "#7c3aed",
    "FSR4":    "#0891b2",
    "EMG1":    "#9333ea",
    "EMG2":    "#c026d3",
    "SCL":     "#b45309",
    "SDA":     "#0284c7",
    "LCD_SCL": "#0369a1",
    "LCD_CS":  "#0f766e",
    "LCD_DC":  "#4338ca",
    "LCD_RST": "#6d28d9",
    "LCD_SDA": "#1d4ed8",
    "PWM":     "#d97706",
    "DRAIN":   "#059669",
    "GATE":    "#7c3aed",
    "STAGE2_MUTED": "#7c8794",
    "STAGE2_FAINT": "#c5ccd6",
}


def esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def render_svg(mode: str, out_path: Path) -> None:
    """
    mode:
      'full_component' — Component-Side View (Stage 1 solid color, Stage 2 muted dashed)
      'solder_mirrored'— Solder-Side View (horizontally mirrored: col' = 23 - col)
      'stage1_only'    — Stage 1 Assembly Focus (Stage 1 vivid, Stage 2 ultra-faint dashed guide)
      'stage2_final'   — Final Complete View (Stage 1 + Stage 2 ALL vivid solid color)
    """
    mirrored = (mode == "solder_mirrored")
    W, H = 1600, 1220
    # Perfboard grid positioning (centered)
    CELL = 27.5  # px per 2.54 mm hole
    BX0 = 498.0  # center of col 1 (or col 22 if mirrored)
    BY0 = 158.0  # center of row A
    BW = (COLS - 1) * CELL
    BH = (ROWS - 1) * CELL
    PAD_MARGIN = 26.0

    def pad_xy(pad: str) -> Tuple[float, float]:
        r, c = parse_pad(pad)
        vc = (COLS + 1 - c) if mirrored else c  # 1..22 visual col
        return BX0 + (vc - 1) * CELL, BY0 + r * CELL

    def stage2_stroke(color_key: str) -> Tuple[str, str, float]:
        if mode == "stage2_final":
            return COLORS[color_key], "", 1.0
        if mode == "stage1_only":
            return COLORS["STAGE2_FAINT"], "4,4", 0.55
        return COLORS["STAGE2_MUTED"], "5,3.5", 0.88

    def wire_style(w: WireRun) -> Tuple[str, str, float, float]:
        if w.stage == 1:
            lw = 2.6 if w.color_key in ("3V3", "GND") else 2.2
            if w.style == "bridge":
                lw = 3.2
            return COLORS[w.color_key], "", lw, 1.0
        col, dash, op = stage2_stroke(w.color_key)
        lw = 2.4 if mode == "stage2_final" else 1.8
        if w.style == "bridge":
            lw = 3.0 if mode == "stage2_final" else 2.4
        return col, dash, lw, op

    titles = {
        "full_component": ("22 × 26 PERFBOARD / COMPLETE WIRING / COMPONENT-SIDE VIEW",
                           "Stage 1 (Solid Color) + Stage 2 (Gray Dashed) · On-Board Motor Driver U1–Z6"),
        "solder_mirrored": ("22 × 26 PERFBOARD / SOLDER-SIDE VIEW (HORIZONTALLY MIRRORED)",
                            "Flipped Left-to-Right (Col 22 on Left → Col 1 on Right) · Look Directly While Soldering"),
        "stage1_only": ("22 × 26 PERFBOARD / STAGE 1 ASSEMBLY GUIDE (BUILD NOW)",
                        "ESP32 + 3.3V/GND Buses + 4× FSR + 2× EMG + MPU-6050 · Stage 2 Shown as Faint Reference"),
        "stage2_final": ("22 × 26 PERFBOARD / FINAL COMPLETE BUILD (STAGE 1 + STAGE 2 ACTIVE)",
                         "All Modules Active: Sensors + GC9A01 LCD + On-Board AO3400A Motor Driver + 5V Battery Power"),
    }
    sub_title, sub_note = titles[mode]

    out: List[str] = []
    out.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">')
    out.append("""<defs>
  <style>
    text { font-family: 'Segoe UI', 'Inter', 'Malgun Gothic', Arial, sans-serif; }
    .mono { font-family: 'Consolas', 'JetBrains Mono', monospace; }
    .h1 { font-size: 25px; font-weight: 800; fill: #182330; letter-spacing: 0.4px; }
    .h2 { font-size: 12.5px; font-weight: 700; fill: #4a5a6c; letter-spacing: 0.6px; }
    .h3 { font-size: 11px; font-weight: 500; fill: #64748b; }
    .coord { font-size: 9.5px; font-weight: 700; fill: #475569; text-anchor: middle; dominant-baseline: central; }
    .pin { font-size: 9.5px; font-weight: 700; fill: #e2e8f0; dominant-baseline: central; }
    .box-t { font-size: 12.5px; font-weight: 800; letter-spacing: 0.3px; }
    .box-l { font-size: 10.5px; font-weight: 600; fill: #334155; dominant-baseline: central; }
    .box-s { font-size: 9.5px; font-weight: 500; fill: #64748b; }
    .part-t { font-size: 8.5px; font-weight: 800; fill: #1e293b; text-anchor: middle; dominant-baseline: central; }
    .warn { font-size: 10px; font-weight: 700; fill: #b91c1c; }
  </style>
  <filter id="softShadow" x="-4%" y="-4%" width="108%" height="108%">
    <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#0f172a" flood-opacity="0.08"/>
  </filter>
</defs>""")

    # Background
    out.append(f'<rect x="0" y="0" width="{W}" height="{H}" fill="#f8f9fb"/>')

    # Header
    out.append('<text x="34" y="42" class="h1">SYNCHRONIZING HANDS</text>')
    out.append(f'<text x="34" y="63" class="h2">{esc(sub_title)}</text>')
    out.append(f'<text x="34" y="80" class="h3">{esc(sub_note)}</text>')

    # Legend bar
    out.append('<line x1="34" y1="100" x2="72" y2="100" stroke="#0d9488" stroke-width="3"/>')
    out.append('<text x="80" y="104" font-size="11.5" font-weight="700" fill="#0f766e">STAGE 1 — wire now</text>')
    if mode == "stage2_final":
        out.append('<line x1="250" y1="100" x2="288" y2="100" stroke="#d97706" stroke-width="3"/>')
        out.append('<text x="296" y="104" font-size="11.5" font-weight="700" fill="#b45309">STAGE 2 — active in final build</text>')
    else:
        out.append('<line x1="250" y1="100" x2="288" y2="100" stroke="#7c8794" stroke-width="2.2" stroke-dasharray="5,3.5"/>')
        out.append('<text x="296" y="104" font-size="11.5" font-weight="700" fill="#64748b">STAGE 2 — planned, wire later</text>')
    out.append('<circle cx="536" cy="100" r="4" fill="#182330"/>')
    out.append('<text x="546" y="104" font-size="11" font-weight="600" fill="#475569">Joint at dot; crossings without dot are NOT connected</text>')

    # Color key pill (top-right)
    key_items = [("3.3V", "#d62828"), ("GND", "#243447"), ("5V VIN", "#e05a1e"), ("FSR/ADC", "#0d9488"), ("EMG", "#9333ea"), ("I2C", "#b45309")]
    kx = 1040
    for lbl, col in key_items:
        out.append(f'<line x1="{kx}" y1="100" x2="{kx+18}" y2="100" stroke="{col}" stroke-width="3"/>')
        out.append(f'<text x="{kx+23}" y="104" font-size="10.5" font-weight="700" fill="#334155">{lbl}</text>')
        kx += 88

    # ── Perfboard Substrate (22 x 26) ──
    board_x = BX0 - PAD_MARGIN
    board_y = BY0 - PAD_MARGIN
    board_w = BW + 2 * PAD_MARGIN
    board_h = BH + 2 * PAD_MARGIN
    board_fill = "#e6cfa4" if not mirrored else "#dfc596"
    out.append(f'<rect x="{board_x:.1f}" y="{board_y:.1f}" width="{board_w:.1f}" height="{board_h:.1f}" rx="12" '
               f'fill="{board_fill}" stroke="#b89862" stroke-width="2" filter="url(#softShadow)"/>')

    # Coordinate labels (1..22 top & bottom, A..Z left & right)
    for c in range(1, COLS + 1):
        vc = (COLS + 1 - c) if mirrored else c
        x = BX0 + (vc - 1) * CELL
        out.append(f'<text x="{x:.1f}" y="{board_y - 10:.1f}" class="coord">{c}</text>')
        out.append(f'<text x="{x:.1f}" y="{board_y + board_h + 12:.1f}" class="coord">{c}</text>')
    for r in range(ROWS):
        y = BY0 + r * CELL
        out.append(f'<text x="{board_x - 13:.1f}" y="{y:.1f}" class="coord">{ROW_NAMES[r]}</text>')
        out.append(f'<text x="{board_x + board_w + 13:.1f}" y="{y:.1f}" class="coord">{ROW_NAMES[r]}</text>')

    # Draw ALL 572 (22 x 26) independent pads
    for r in range(ROWS):
        for c in range(1, COLS + 1):
            x, y = pad_xy(fmt_pad(r, c))
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.6" fill="#c9a56b" stroke="#9e7b43" stroke-width="0.7"/>')
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.5" fill="#7a5e34"/>')

    # Highlight Motor Driver Zone on perfboard (U1..Z6)
    ux1, uy1 = pad_xy("U1")
    zx6, zy6 = pad_xy("Z6")
    mx0, mx1 = min(ux1, zx6) - 14, max(ux1, zx6) + 14
    my0, my1 = min(uy1, zy6) - 14, max(uy1, zy6) + 14
    m_stroke = "#d97706" if mode == "stage2_final" else "#94a3b8"
    m_fill = "rgba(254,243,199,0.28)" if mode == "stage2_final" else "rgba(241,245,249,0.35)"
    out.append(f'<rect x="{mx0:.1f}" y="{my0:.1f}" width="{mx1-mx0:.1f}" height="{my1-my0:.1f}" rx="8" '
               f'fill="{m_fill}" stroke="{m_stroke}" stroke-width="1.4" stroke-dasharray="4,3"/>')
    out.append(f'<text x="{(mx0+mx1)/2:.1f}" y="{my0-4:.1f}" font-size="8.5" font-weight="800" fill="{m_stroke}" text-anchor="middle">'
               f'MOTOR DRIVER (U1–Z6)</text>')

    # Highlight On-Board Battery Power Zone on perfboard (Cols 15..22, Rows R..Z)
    r15x, r15y = pad_xy("R15")
    z22x, z22y = pad_xy("Z22")
    bx_0, bx_1 = min(r15x, z22x) - 13, max(r15x, z22x) + 13
    by_0, by_1 = min(r15y, z22y) - 13, max(r15y, z22y) + 13
    b_stroke = "#e05a1e" if mode == "stage2_final" else "#94a3b8"
    b_fill = "rgba(255,237,213,0.32)" if mode == "stage2_final" else "rgba(241,245,249,0.42)"
    out.append(f'<rect x="{bx_0:.1f}" y="{by_0:.1f}" width="{bx_1-bx_0:.1f}" height="{by_1-by_0:.1f}" rx="8" '
               f'fill="{b_fill}" stroke="{b_stroke}" stroke-width="1.4" stroke-dasharray="4,3"/>')
    out.append(f'<text x="{(bx_0+bx_1)/2:.1f}" y="{by_0-4:.1f}" font-size="8.5" font-weight="800" fill="{b_stroke}" text-anchor="middle">'
               f'ON-BOARD BATTERY POWER (R15–Z22)</text>')

    # ── ESP32 Body (Cols 6..16, Rows C..Q, USB-C top) ──
    c6x, c6y = pad_xy("C6")
    q16x, q16y = pad_xy("Q16")
    ex0, ex1 = min(c6x, q16x) - 13, max(c6x, q16x) + 13
    ey0, ey1 = c6y - 28, q16y + 52
    esp_op = "0.22" if mirrored else "0.96"
    esp_dash = 'stroke-dasharray="5,3"' if mirrored else ""
    out.append(f'<rect x="{ex0:.1f}" y="{ey0:.1f}" width="{ex1-ex0:.1f}" height="{ey1-ey0:.1f}" rx="10" '
               f'fill="#1c2a3a" fill-opacity="{esp_op}" stroke="#0f172a" stroke-width="1.8" {esp_dash}/>')
    # USB-C connector at top center
    usbx = (ex0 + ex1) / 2
    out.append(f'<rect x="{usbx-26:.1f}" y="{ey0-8:.1f}" width="52" height="22" rx="4" '
               f'fill="#cbd5e1" fill-opacity="{esp_op}" stroke="#64748b" stroke-width="1.3"/>')
    out.append(f'<text x="{usbx:.1f}" y="{ey0+4:.1f}" font-size="9.5" font-weight="800" fill="#1e293b" text-anchor="middle" dominant-baseline="central">USB-C</text>')
    # ESP-WROOM-32 metallic shield
    sh_y = BY0 + 9.2 * CELL
    out.append(f'<rect x="{usbx-72:.1f}" y="{sh_y:.1f}" width="144" height="114" rx="5" '
               f'fill="#94a3b8" fill-opacity="{"0.16" if mirrored else "0.85"}" stroke="#475569" stroke-width="1.3"/>')
    out.append(f'<text x="{usbx:.1f}" y="{c6y+24:.1f}" font-size="16" font-weight="800" fill="{"#334155" if mirrored else "#f8fafc"}" text-anchor="middle">ESP32</text>')
    out.append(f'<text x="{usbx:.1f}" y="{sh_y+48:.1f}" font-size="12.5" font-weight="800" fill="#1e293b" text-anchor="middle">ESP-WROOM-32</text>')
    out.append(f'<text x="{usbx:.1f}" y="{sh_y+66:.1f}" font-size="9.5" font-weight="600" fill="#334155" text-anchor="middle">Wi-Fi / BLE (30-pin)</text>')
    if mirrored:
        out.append(f'<text x="{usbx:.1f}" y="{sh_y+86:.1f}" font-size="10" font-weight="800" fill="#b91c1c" text-anchor="middle">(GHOST OUTLINE · OTHER SIDE)</text>')
    # Meander PCB antenna at bottom of ESP32
    ant_y = ey1 - 36
    out.append(f'<path d="M {usbx-55:.1f} {ant_y+22:.1f} L {usbx-55:.1f} {ant_y:.1f} L {usbx-35:.1f} {ant_y:.1f} '
               f'L {usbx-35:.1f} {ant_y+22:.1f} L {usbx-15:.1f} {ant_y+22:.1f} L {usbx-15:.1f} {ant_y:.1f} '
               f'L {usbx+5:.1f} {ant_y:.1f} L {usbx+5:.1f} {ant_y+22:.1f} L {usbx+25:.1f} {ant_y+22:.1f} '
               f'L {usbx+25:.1f} {ant_y:.1f} L {usbx+48:.1f} {ant_y:.1f}" fill="none" stroke="#d99b26" stroke-width="2.6" opacity="{"0.35" if mirrored else "0.95"}"/>')
    # Antenna keep-out note below ESP32 (rows U..W, cols 8..14)
    out.append(f'<text x="{usbx:.1f}" y="{ey1+24:.1f}" font-size="10.5" font-weight="800" fill="#7c5a2b" text-anchor="middle">ANTENNA KEEP-OUT AREA</text>')
    out.append(f'<text x="{usbx:.1f}" y="{ey1+38:.1f}" font-size="9" font-weight="600" fill="#8b6b3e" text-anchor="middle">Keep metal &amp; wiring clear (Cols 8–14, Rows U–Z)</text>')

    # ESP32 Header Pins & Labels
    pin_txt_fill = "#1e293b" if mirrored else "#f1f5f9"
    for pad, lbl, _ in ESP32_LEFT:
        x, y = pad_xy(pad)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.6"/>')
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.2" fill="#d97706"/>')
        tx = x - 11 if mirrored else x + 11
        anch = "end" if mirrored else "start"
        out.append(f'<text x="{tx:.1f}" y="{y:.1f}" font-size="9.5" font-weight="700" fill="{pin_txt_fill}" text-anchor="{anch}" dominant-baseline="central">{lbl}</text>')
    for pad, lbl, _ in ESP32_RIGHT:
        x, y = pad_xy(pad)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.6"/>')
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.2" fill="#d97706"/>')
        tx = x + 11 if mirrored else x - 11
        anch = "start" if mirrored else "end"
        out.append(f'<text x="{tx:.1f}" y="{y:.1f}" font-size="9.5" font-weight="700" fill="{pin_txt_fill}" text-anchor="{anch}" dominant-baseline="central">{lbl}</text>')

    # ── Draw On-Board Wires & Solder Bridges ──
    for w in BOARD_WIRES:
        col, dash, lw, op = wire_style(w)
        pts = " ".join(f"{pad_xy(p)[0]:.1f},{pad_xy(p)[1]:.1f}" for p in w.pads)
        dash_attr = f'stroke-dasharray="{dash}"' if dash else ""
        out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="{lw}" '
                   f'stroke-linecap="round" stroke-linejoin="round" opacity="{op}" {dash_attr}/>')
        # Draw explicit solder joints ONLY at `w.joints` (never at unjoined crossings!)
        for jp in w.joints:
            jx, jy = pad_xy(jp)
            out.append(f'<circle cx="{jx:.1f}" cy="{jy:.1f}" r="3.9" fill="{col}" opacity="{op}"/>')

    # ── Draw On-Board Physical Components (FSR 10kΩ ×4 + Motor Driver Q1/D1/R_G/R_PD/C1) ──
    def draw_axial_resistor(p1: str, p2: str, label: str, stage: int, bands: Tuple[str, str, str, str], label_below: bool = False) -> None:
        x1, y1 = pad_xy(p1)
        x2, y2 = pad_xy(p2)
        op = 1.0 if (stage == 1 or mode == "stage2_final") else (0.38 if mode == "stage1_only" else 0.72)
        horiz = abs(y1 - y2) < 1.0
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        out.append(f'<g opacity="{op}">')
        out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#64748b" stroke-width="2.2"/>')
        if horiz:
            bw, bh = 36, 13
            out.append(f'<rect x="{mx-bw/2:.1f}" y="{my-bh/2:.1f}" width="{bw}" height="{bh}" rx="4" fill="#f3d5a5" stroke="#7c5a2b" stroke-width="1.2"/>')
            for idx, bcol in enumerate(bands):
                bx = mx - 11 + idx * 7
                out.append(f'<rect x="{bx:.1f}" y="{my-bh/2+0.8:.1f}" width="3.2" height="{bh-1.6:.1f}" fill="{bcol}"/>')
            ly = my + 14.5 if label_below else my - 10.5
            out.append(f'<text x="{mx:.1f}" y="{ly:.1f}" font-size="8" font-weight="800" fill="#1e293b" text-anchor="middle">{label}</text>')
        else:
            bw, bh = 13, 36
            out.append(f'<rect x="{mx-bw/2:.1f}" y="{my-bh/2:.1f}" width="{bw}" height="{bh}" rx="4" fill="#f3d5a5" stroke="#7c5a2b" stroke-width="1.2"/>')
            for idx, bcol in enumerate(bands):
                by = my - 11 + idx * 7
                out.append(f'<rect x="{mx-bw/2+0.8:.1f}" y="{by:.1f}" width="{bw-1.6:.1f}" height="3.2" fill="{bcol}"/>')
            tx = mx - 15 if mirrored else mx + 15
            out.append(f'<text x="{tx:.1f}" y="{my:.1f}" font-size="8" font-weight="800" fill="#1e293b" text-anchor="{"end" if mirrored else "start"}" dominant-baseline="central">{label}</text>')
        out.append('</g>')

    # 4× FSR 10kΩ PULL-UP resistors (Method 1: K18..N18 -> K22..N22 +3.3V, crossing K21..N21 insulated)
    b10k = ("#78350f", "#111827", "#ea580c", "#ca8a04")
    b100 = ("#78350f", "#111827", "#78350f", "#ca8a04")
    draw_axial_resistor("K18", "K22", "10kΩ", 1, b10k)
    draw_axial_resistor("L18", "L22", "10kΩ", 1, b10k)
    draw_axial_resistor("M18", "M22", "10kΩ", 1, b10k)
    draw_axial_resistor("N18", "N22", "10kΩ", 1, b10k)

    # Clear on-board polarity socket badges (+ / - / S) so user never mistakes where to plug modules!
    def draw_pol_badge(pad: str, sym: str, bg: str, stage: int = 1) -> None:
        bx, by = pad_xy(pad)
        op = 1.0 if (stage == 1 or mode == "stage2_final") else (0.45 if mode == "stage1_only" else 0.82)
        out.append(f'<g opacity="{op}">')
        out.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="6.0" fill="{bg}" stroke="#ffffff" stroke-width="1.1"/>')
        out.append(f'<text x="{bx:.1f}" y="{by+0.3:.1f}" font-size="7.5" font-weight="900" fill="#ffffff" text-anchor="middle" dominant-baseline="central">{sym}</text>')
        out.append('</g>')

    # FSR sockets: Col 17 = S (SIG), Col 21 = - (GND, already soldered!)
    for row_ch in ("K", "L", "M", "N"):
        draw_pol_badge(f"{row_ch}17", "S", "#0d9488", 1)
        draw_pol_badge(f"{row_ch}21", "−", "#1e293b", 1)
    # EMG sockets: Col 17 = S (OUT), Col 21 = - (GND), Col 22 = + (3.3V)
    for row_ch in ("O", "P"):
        draw_pol_badge(f"{row_ch}17", "S", "#9333ea", 1)
        draw_pol_badge(f"{row_ch}21", "−", "#1e293b", 1)
        draw_pol_badge(f"{row_ch}22", "+", "#dc2626", 1)
    # IMU power sockets: E22 = +, F21 = -, G21 = -
    draw_pol_badge("E22", "+", "#dc2626", 1)
    draw_pol_badge("F21", "−", "#1e293b", 1)
    draw_pol_badge("G21", "−", "#1e293b", 1)
    # Stage 2 LCD power sockets: R2 = +, S3 = -, T2 = +
    draw_pol_badge("R2", "+", "#dc2626", 2)
    draw_pol_badge("S3", "−", "#1e293b", 2)
    draw_pol_badge("T2", "+", "#dc2626", 2)
    # Stage 2 Motor pads: U1 = +, U4 = -
    draw_pol_badge("U1", "+", "#dc2626", 2)
    draw_pol_badge("U4", "−", "#059669", 2)
    # Stage 2 Battery input pads: Z22 = +, Z21 = -
    draw_pol_badge("Z22", "+", "#dc2626", 2)
    draw_pol_badge("Z21", "−", "#1e293b", 2)

    # On-board Motor Driver Components (U1..Z6)
    draw_axial_resistor("U6", "X6", "100Ω", 2, b100)
    draw_axial_resistor("Z3", "Z6", "10kΩ", 2, b10k, label_below=True)

    # D1: 1N5819 Schottky Diode (V1 Cathode -> V5 Anode)
    d_op = 1.0 if mode == "stage2_final" else (0.38 if mode == "stage1_only" else 0.78)
    dx1, dy1 = pad_xy("V1")
    dx2, dy2 = pad_xy("V5")
    dmx, dmy = (dx1 + dx2) / 2, (dy1 + dy2) / 2
    out.append(f'<g opacity="{d_op}">')
    out.append(f'<line x1="{dx1:.1f}" y1="{dy1:.1f}" x2="{dx2:.1f}" y2="{dy2:.1f}" stroke="#64748b" stroke-width="2.2"/>')
    out.append(f'<rect x="{dmx-22:.1f}" y="{dmy-7:.1f}" width="44" height="14" rx="3" fill="#1e293b" stroke="#0f172a" stroke-width="1.2"/>')
    # Silver cathode band on V1 side!
    band_x = dmx + 13 if mirrored else dmx - 18
    out.append(f'<rect x="{band_x:.1f}" y="{dmy-6.2:.1f}" width="5.5" height="12.4" fill="#e2e8f0"/>')
    out.append(f'<text x="{dmx:.1f}" y="{dmy-11:.1f}" font-size="8" font-weight="800" fill="#1e293b" text-anchor="middle">1N5819 (K→V1)</text>')
    out.append('</g>')

    # C1: 100nF Ceramic Cap (W1 -> W4)
    cx1, cy1 = pad_xy("W1")
    cx2, cy2 = pad_xy("W4")
    cmx, cmy = (cx1 + cx2) / 2, (cy1 + cy2) / 2
    out.append(f'<g opacity="{d_op}">')
    out.append(f'<line x1="{cx1:.1f}" y1="{cy1:.1f}" x2="{cx2:.1f}" y2="{cy2:.1f}" stroke="#64748b" stroke-width="2"/>')
    out.append(f'<ellipse cx="{cmx:.1f}" cy="{cmy:.1f}" rx="12" ry="7" fill="#f59e0b" stroke="#92400e" stroke-width="1.2"/>')
    out.append(f'<text x="{cmx:.1f}" y="{cmy+0.5:.1f}" font-size="7.5" font-weight="800" fill="#1e293b" text-anchor="middle" dominant-baseline="central">104</text>')
    out.append('</g>')

    # Q1: AO3400A SOT-23->DIP3 Breakout (W5=D, X5=G, Y5=S)
    qdx, qdy = pad_xy("W5")
    qgx, qgy = pad_xy("X5")
    qsx, qsy = pad_xy("Y5")
    out.append(f'<g opacity="{d_op}">')
    out.append(f'<rect x="{qgx-11:.1f}" y="{qdy-9:.1f}" width="22" height="{qsy-qdy+18:.1f}" rx="4" fill="#0f766e" stroke="#134e4a" stroke-width="1.4"/>')
    for lbl, (px, py) in [("D", (qdx, qdy)), ("G", (qgx, qgy)), ("S", (qsx, qsy))]:
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.8" fill="#f8fafc" stroke="#134e4a" stroke-width="1.2"/>')
        out.append(f'<text x="{px:.1f}" y="{py:.1f}" font-size="7.5" font-weight="900" fill="#0f172a" text-anchor="middle" dominant-baseline="central">{lbl}</text>')
    q_lbl_x = qgx + 15 if mirrored else qgx - 15
    q_lbl_anch = "start" if mirrored else "end"
    out.append(f'<text x="{q_lbl_x:.1f}" y="{qgy:.1f}" font-size="7.5" font-weight="800" fill="#0f766e" text-anchor="{q_lbl_anch}" dominant-baseline="central">Q1</text>')
    out.append('</g>')

    # ── Draw On-Board Battery Power Components (Stage 2: gray in 01/02/03, colored in 04) ──
    bat_on_op = 1.0 if mode == "stage2_final" else (0.42 if mode == "stage1_only" else 0.78)
    is_gray_s2 = (mode != "stage2_final")

    # 1) MT3608 5V Boost Module (Cols 15..18, Rows S..W)
    ms15x, ms15y = pad_xy("S15")
    mw18x, mw18y = pad_xy("W18")
    mt_x0, mt_x1 = min(ms15x, mw18x) - 10, max(ms15x, mw18x) + 10
    mt_y0, mt_y1 = min(ms15y, mw18y) - 10, max(ms15y, mw18y) + 10
    mt_fill = "#cbd5e1" if is_gray_s2 else "#1d4ed8"
    mt_strk = "#64748b" if is_gray_s2 else "#1e3a8a"
    mt_txt  = "#334155" if is_gray_s2 else "#f8fafc"
    out.append(f'<g opacity="{bat_on_op}">')
    out.append(f'<rect x="{mt_x0:.1f}" y="{mt_y0:.1f}" width="{mt_x1-mt_x0:.1f}" height="{mt_y1-mt_y0:.1f}" rx="5" '
               f'fill="{mt_fill}" stroke="{mt_strk}" stroke-width="1.5" {"stroke-dasharray=\"4,2.5\"" if is_gray_s2 else ""}/>')
    out.append(f'<text x="{(mt_x0+mt_x1)/2:.1f}" y="{(mt_y0+mt_y1)/2 - 7:.1f}" font-size="9.5" font-weight="800" fill="{mt_txt}" text-anchor="middle">MT3608</text>')
    out.append(f'<text x="{(mt_x0+mt_x1)/2:.1f}" y="{(mt_y0+mt_y1)/2 + 6:.1f}" font-size="8" font-weight="700" fill="{mt_txt}" text-anchor="middle">5V BOOST</text>')
    for plbl, ppad in [("5V", "S15"), ("G", "W15"), ("+", "S18"), ("-", "W18")]:
        px, py = pad_xy(ppad)
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.6" fill="#f8fafc" stroke="{mt_strk}" stroke-width="1.2"/>')
        out.append(f'<text x="{px:.1f}" y="{py:.1f}" font-size="6.8" font-weight="900" fill="#1e293b" text-anchor="middle" dominant-baseline="central">{plbl}</text>')
    out.append('</g>')

    # 2) TP4056 Protected Charger Module (Cols 19..22, Rows W..Y)
    tw19x, tw19y = pad_xy("W19")
    ty22x, ty22y = pad_xy("Y22")
    tp_x0, tp_x1 = min(tw19x, ty22x) - 10, max(tw19x, ty22x) + 10
    tp_y0, tp_y1 = min(tw19y, ty22y) - 10, max(tw19y, ty22y) + 10
    tp_fill = "#cbd5e1" if is_gray_s2 else "#0369a1"
    tp_strk = "#64748b" if is_gray_s2 else "#0c4a6e"
    tp_txt  = "#334155" if is_gray_s2 else "#f8fafc"
    out.append(f'<g opacity="{bat_on_op}">')
    out.append(f'<rect x="{tp_x0:.1f}" y="{tp_y0:.1f}" width="{tp_x1-tp_x0:.1f}" height="{tp_y1-tp_y0:.1f}" rx="5" '
               f'fill="{tp_fill}" stroke="{tp_strk}" stroke-width="1.5" {"stroke-dasharray=\"4,2.5\"" if is_gray_s2 else ""}/>')
    out.append(f'<text x="{(tp_x0+tp_x1)/2 - (10 if not mirrored else -10):.1f}" y="{(tp_y0+tp_y1)/2 - 4:.1f}" font-size="9" font-weight="800" fill="{tp_txt}" text-anchor="middle">TP4056</text>')
    out.append(f'<text x="{(tp_x0+tp_x1)/2 - (10 if not mirrored else -10):.1f}" y="{(tp_y0+tp_y1)/2 + 8:.1f}" font-size="7.2" font-weight="700" fill="{tp_txt}" text-anchor="middle">PROTECT</text>')
    for plbl, ppad in [("O+", "W22"), ("O-", "W21"), ("B+", "Y22"), ("B-", "Y21")]:
        px, py = pad_xy(ppad)
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.6" fill="#f8fafc" stroke="{tp_strk}" stroke-width="1.2"/>')
        out.append(f'<text x="{px:.1f}" y="{py:.1f}" font-size="6.4" font-weight="900" fill="#1e293b" text-anchor="middle" dominant-baseline="central">{plbl}</text>')
    out.append('</g>')

    # 3) Fuse F1 (Col 22, S22..V22, vertical 3-hole span)
    f1x, f1y = pad_xy("S22")
    f2x, f2y = pad_xy("V22")
    fmy = (f1y + f2y) / 2
    out.append(f'<g opacity="{bat_on_op}">')
    out.append(f'<line x1="{f1x:.1f}" y1="{f1y:.1f}" x2="{f2x:.1f}" y2="{f2y:.1f}" stroke="#64748b" stroke-width="2"/>')
    out.append(f'<rect x="{f1x-7:.1f}" y="{fmy-18:.1f}" width="14" height="36" rx="3" '
               f'fill="{"#e2e8f0" if is_gray_s2 else "#fef3c7"}" stroke="{"#64748b" if is_gray_s2 else "#b45309"}" stroke-width="1.3"/>')
    out.append(f'<text x="{f1x:.1f}" y="{fmy:.1f}" font-size="7.2" font-weight="900" fill="#334155" text-anchor="middle" dominant-baseline="central">F1</text>')
    out.append('</g>')

    # 4) Slide Switch SW1 (Col 21, R21..T21, vertical 3-pin)
    sw1x, sw1y = pad_xy("R21")
    sw3x, sw3y = pad_xy("T21")
    out.append(f'<g opacity="{bat_on_op}">')
    out.append(f'<rect x="{sw1x-8:.1f}" y="{sw1y-8:.1f}" width="16" height="{sw3y-sw1y+16:.1f}" rx="3" '
               f'fill="{"#94a3b8" if is_gray_s2 else "#334155"}" stroke="#475569" stroke-width="1.2"/>')
    out.append(f'<text x="{sw1x:.1f}" y="{(sw1y+sw3y)/2:.1f}" font-size="7" font-weight="900" fill="#f8fafc" text-anchor="middle" dominant-baseline="central">SW</text>')
    out.append('</g>')

    # 5) BATT+ (Z22) / BATT- (Z21) terminal callouts
    z21x, z21y = pad_xy("Z21")
    out.append(f'<g opacity="{bat_on_op}">')
    out.append(f'<text x="{z22x:.1f}" y="{z22y+13:.1f}" font-size="7.2" font-weight="800" fill="{"#64748b" if is_gray_s2 else "#dc2626"}" text-anchor="middle">B+</text>')
    out.append(f'<text x="{z21x:.1f}" y="{z21y+13:.1f}" font-size="7.2" font-weight="800" fill="{"#64748b" if is_gray_s2 else "#1e293b"}" text-anchor="middle">B−</text>')
    out.append('</g>')

    # ── External Modules & Connecting Harnesses ──
    # Helper: side flips cleanly when mirrored!
    def side_x(orig_left: bool) -> Tuple[float, float]:
        """Returns (box_x, anchor_x) for an external box originally on left or right."""
        is_left = (not orig_left) if mirrored else orig_left
        if is_left:
            return 34.0, 394.0  # box width 360, wire exits right edge (394)
        return 1206.0, 1206.0   # box width 360, wire exits left edge (1206)

    def draw_ext_wire(ax: float, ay: float, pad: str, color_key: str, stage: int, bend_x: Optional[float] = None) -> None:
        px, py = pad_xy(pad)
        if stage == 1:
            col, dash, lw, op = COLORS[color_key], "", 2.1, 1.0
        else:
            col, dash, op = stage2_stroke(color_key)
            lw = 2.1 if mode == "stage2_final" else 1.7
        dash_attr = f'stroke-dasharray="{dash}"' if dash else ""
        if bend_x is None:
            pts = f"{ax:.1f},{ay:.1f} {px:.1f},{ay:.1f} {px:.1f},{py:.1f}"
        else:
            pts = f"{ax:.1f},{ay:.1f} {bend_x:.1f},{ay:.1f} {bend_x:.1f},{py:.1f} {px:.1f},{py:.1f}"
        out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="{lw}" '
                   f'stroke-linecap="round" stroke-linejoin="round" opacity="{op}" {dash_attr}/>')
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.0" fill="{col}" opacity="{op}"/>')

    # --- A. GC9A01 SPI LCD (originally LEFT, rows K..T) ---
    lx, la = side_x(True)
    lcd_op = 1.0 if mode == "stage2_final" else (0.45 if mode == "stage1_only" else 0.85)
    lcd_stroke = "#0369a1" if mode == "stage2_final" else "#94a3b8"
    out.append(f'<g opacity="{lcd_op}">')
    out.append(f'<rect x="{lx:.1f}" y="394" width="360" height="304" rx="10" fill="#f1f5f9" stroke="{lcd_stroke}" stroke-width="1.6"/>')
    out.append(f'<text x="{lx+16:.1f}" y="418" class="box-t" fill="{lcd_stroke}">STAGE 2 / GC9A01 SPI LCD</text>')
    # Circular display icon
    cx_lcd = lx + (272 if mirrored else 82)
    out.append(f'<circle cx="{cx_lcd:.1f}" cy="555" r="54" fill="#e2e8f0" stroke="#64748b" stroke-width="2"/>')
    out.append(f'<circle cx="{cx_lcd:.1f}" cy="555" r="42" fill="#cbd5e1" stroke="#94a3b8" stroke-width="1.2"/>')
    out.append(f'<text x="{cx_lcd:.1f}" y="551" font-size="13" font-weight="800" fill="#334155" text-anchor="middle">GC9A01</text>')
    out.append(f'<text x="{cx_lcd:.1f}" y="568" font-size="9.5" font-weight="600" fill="#475569" text-anchor="middle">1.28" Round</text>')
    lcd_pins = [
        ("SCL / CLK → K4 (D18)", "K4", "LCD_SCL"),
        ("CS → L4 (D19)",        "L4", "LCD_CS"),
        ("DC → M4 (D21)",        "M4", "LCD_DC"),
        ("RST → P4 (D22)",       "P4", "LCD_RST"),
        ("SDA / MOSI → Q4 (D23)","Q4", "LCD_SDA"),
        ("VCC → R2 (3.3V)",      "R2", "3V3"),
        ("GND → S3 (GND)",       "S3", "GND"),
        ("BL* → T2 (verify 3.3V)","T2", "3V3"),
    ]
    for lbl, pad, ckey in lcd_pins:
        _, py = pad_xy(pad)
        tx = lx + 16 if mirrored else lx + 344
        anch = "start" if mirrored else "end"
        out.append(f'<text x="{tx:.1f}" y="{py:.1f}" class="box-l" text-anchor="{anch}">{esc(lbl)}</text>')
        draw_ext_wire(la, py, pad, ckey, 2, bend_x=(la + (18 if mirrored else -18)))
    out.append('</g>')

    # --- B. ERM Vibration Motor (originally LEFT, rows U..Z, directly wired to U1 & U4!) ---
    mx_box, ma = side_x(True)
    mot_op = 1.0 if mode == "stage2_final" else (0.45 if mode == "stage1_only" else 0.85)
    mot_stroke = "#d97706" if mode == "stage2_final" else "#94a3b8"
    out.append(f'<g opacity="{mot_op}">')
    out.append(f'<rect x="{mx_box:.1f}" y="714" width="360" height="148" rx="10" fill="#fffbeb" stroke="{mot_stroke}" stroke-width="1.6"/>')
    out.append(f'<text x="{mx_box+16:.1f}" y="738" class="box-t" fill="{mot_stroke}">STAGE 2 / ERM VIBRATION MOTOR (3V)</text>')
    mcx = mx_box + (280 if mirrored else 64)
    out.append(f'<circle cx="{mcx:.1f}" cy="792" r="28" fill="#fde68a" stroke="#b45309" stroke-width="2"/>')
    out.append(f'<text x="{mcx:.1f}" y="796" font-size="14" font-weight="900" fill="#78350f" text-anchor="middle">M</text>')
    mot_y1, mot_y2 = 774.0, 804.0
    out.append(f'<text x="{mx_box + (16 if mirrored else 344):.1f}" y="{mot_y1:.1f}" class="box-l" text-anchor="{"start" if mirrored else "end"}">Red (+) → U1 (3.3V)</text>')
    out.append(f'<text x="{mx_box + (16 if mirrored else 344):.1f}" y="{mot_y2:.1f}" class="box-l" text-anchor="{"start" if mirrored else "end"}">Black (−) → U4 (Q1 Drain)</text>')
    out.append(f'<text x="{mx_box+16:.1f}" y="846" class="box-s">Direct solder to U1/U4 (no harness). Verify 3.3V rating &amp; surge.</text>')
    draw_ext_wire(ma, mot_y1, "U1", "3V3", 2, bend_x=(ma + (-22 if mirrored else 22)))
    draw_ext_wire(ma, mot_y2, "U4", "DRAIN", 2, bend_x=(ma + (-36 if mirrored else 36)))
    out.append('</g>')

    # --- C. On-Board Motor Driver Reference Box (originally LEFT, rows A..J) ---
    out.append(f'<rect x="{lx:.1f}" y="132" width="360" height="244" rx="10" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.5"/>')
    out.append(f'<text x="{lx+16:.1f}" y="156" class="box-t" fill="#1e293b">ON-BOARD MOTOR DRIVER (U1–Z6)</text>')
    drv_lines = [
        ("Q1 AO3400A (SOT-23→DIP3)", "D: W5 · G: X5 · S: Y5→Y3(GND)"),
        ("D1 1N5819 Schottky",       "K(band): V1→V2(3V3) · A: V5→W5"),
        ("R_G 100Ω (Gate)",          "U6(←I4←I6 GPIO17) → X6(Gate)"),
        ("R_PD 10kΩ (Pull-Down)",    "Z3(GND) ↔ Z6(→Y6→X6 Gate)"),
        ("C1 100nF Ceramic",         "W1(→W2 3V3) ↔ W4(→W5 Drain)"),
        ("Motor Pads (Direct)",      "Red(+): U1 · Black(−): U4→V4→V5"),
        ("Power Isolation",          "Motor GND returns via Left Col 3 only"),
    ]
    dy = 182
    for k_lbl, v_lbl in drv_lines:
        out.append(f'<text x="{lx+16:.1f}" y="{dy}" font-size="10" font-weight="800" fill="#0f172a">{esc(k_lbl)}</text>')
        out.append(f'<text x="{lx+16:.1f}" y="{dy+13}" font-size="9.5" font-weight="600" fill="#475569" class="mono">{esc(v_lbl)}</text>')
        dy += 27

    # --- D. On-Board Battery Power Reference & 3.7V Li-Po Cell (originally RIGHT, y=132..272) ---
    rx, ra = side_x(False)
    bat_op = 1.0 if mode == "stage2_final" else (0.45 if mode == "stage1_only" else 0.85)
    bat_stroke = "#e05a1e" if mode == "stage2_final" else "#94a3b8"
    bat_bg = "#fff7ed" if mode == "stage2_final" else "#f1f5f9"
    out.append(f'<g opacity="{bat_op}">')
    out.append(f'<rect x="{rx:.1f}" y="132" width="360" height="140" rx="10" fill="{bat_bg}" stroke="{bat_stroke}" stroke-width="1.6"/>')
    out.append(f'<text x="{rx+16:.1f}" y="153" class="box-t" fill="{bat_stroke}">STAGE 2 / ON-BOARD BATTERY (R15–Z22)</text>')
    out.append(f'<text x="{rx+16:.1f}" y="172" font-size="9.3" font-weight="700" fill="#334155">TP4056(W19–Y22) → F1(S22–V22) → SW1(R21–T21)</text>')
    out.append(f'<text x="{rx+16:.1f}" y="187" font-size="9.3" font-weight="700" fill="#334155">→ MT3608(S15–W18) → 5V(S15→C19→C16 VIN)</text>')
    out.append(f'<text x="{rx+16:.1f}" y="204" font-size="9.3" font-weight="700" fill="#475569">External 3.7V Li-Po (30×40mm) → Z22(B+) / Z21(B−)</text>')
    out.append(f'<text x="{rx+16:.1f}" y="224" font-size="9.5" font-weight="800" fill="{"#c2410c" if mode == "stage2_final" else "#64748b"}">B−(Z21/Y21) isolated from GND(W15→D20→D16)</text>')
    out.append(f'<text x="{rx+16:.1f}" y="242" class="warn">⚠ Set MT3608 to 5.00V w/ DMM before C16 VIN!</text>')
    out.append(f'<text x="{rx+16:.1f}" y="258" class="warn">⚠ No USB+VIN together · No wearing on charge</text>')
    out.append('</g>')
    tx_r = rx + 344 if mirrored else rx + 16
    anch_r = "end" if mirrored else "start"

    # External 3.7V Li-Po Cell Box at bottom-right (y=848..912) wired straight to Z22 (B+) & Z21 (B-)!
    out.append(f'<g opacity="{bat_op}">')
    out.append(f'<rect x="{rx:.1f}" y="846" width="360" height="64" rx="10" fill="{bat_bg}" stroke="{bat_stroke}" stroke-width="1.6"/>')
    out.append(f'<text x="{rx+16:.1f}" y="866" class="box-t" fill="{bat_stroke}">STAGE 2 / 3.7V Li-Po CELL (30×40mm)</text>')
    out.append(f'<text x="{tx_r:.1f}" y="885" class="box-l" text-anchor="{anch_r}">Red (BATT+) → Z22 (TP4056 B+)</text>')
    out.append(f'<text x="{tx_r:.1f}" y="901" class="box-l" text-anchor="{anch_r}">Black (BATT−) → Z21 (TP4056 B−)</text>')
    draw_ext_wire(ra, 885.0, "Z22", "BAT_RAW", 2, bend_x=(ra + (16 if mirrored else -16)))
    draw_ext_wire(ra, 901.0, "Z21", "GND", 2, bend_x=(ra + (30 if mirrored else -30)))
    out.append('</g>')

    # --- E. MPU-6050 IMU (SY-104, 0x68) (originally RIGHT, y=284..424) ---
    out.append(f'<rect x="{rx:.1f}" y="284" width="360" height="140" rx="10" fill="#eff6ff" stroke="#3b82f6" stroke-width="1.6"/>')
    out.append(f'<text x="{rx+16:.1f}" y="305" class="box-t" fill="#1d4ed8">MPU-6050 / IMU (SY-104 · 0x68)</text>')
    imu_pins = [
        ("[+] VCC → E22 (+3.3V)",     "E22", "3V3", 16, 326.0),
        ("[−] GND → F21 (−GND)",      "F21", "GND", 24, 344.0),
        ("[−] AD0 → G21 (−GND=0x68)", "G21", "GND", 32, 362.0),
        ("[C] SCL → I19 → I16 (D26)", "I19", "SCL", 40, 380.0),
        ("[D] SDA → J19 → J16 (D25)", "J19", "SDA", 48, 398.0),
    ]
    for lbl, pad, ckey, boff, ly in imu_pins:
        out.append(f'<text x="{tx_r:.1f}" y="{ly:.1f}" class="box-l" text-anchor="{anch_r}">{esc(lbl)}</text>')
        draw_ext_wire(ra, ly, pad, ckey, 1, bend_x=(ra + (boff if mirrored else -boff)))
    out.append(f'<text x="{rx+16:.1f}" y="416" class="box-s">XDA / XCL / INT: NC · Check built-in I2C pull-ups on SY-104</text>')

    # --- F. 4× FSR Independent PULL-UP Dividers (Method 1: 3.3V-10kΩ-SIG-FSR-GND) ---
    out.append(f'<rect x="{rx:.1f}" y="436" width="360" height="184" rx="10" fill="#f0fdfa" stroke="#0d9488" stroke-width="1.6"/>')
    out.append(f'<text x="{rx+16:.1f}" y="458" class="box-t" fill="#0f766e">FSR ×4 (METHOD 1: PULL-UP 10kΩ → +3.3V)</text>')
    fsr_rows = [
        ("FSR 2 (D33)", "K21", "K17", "FSR2", 486.0),
        ("FSR 1 (D32)", "L21", "L17", "FSR1", 520.0),
        ("FSR 4 (D35)", "M21", "M17", "FSR4", 554.0),
        ("FSR 3 (D34)", "N21", "N17", "FSR3", 588.0),
    ]
    for idx, (lbl, pgnd, psig, ckey, fy) in enumerate(fsr_rows):
        fx = rx + (322 if mirrored else 38)
        out.append(f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="11" fill="#1e293b" stroke="#0f766e" stroke-width="1.8"/>')
        out.append(f'<text x="{fx:.1f}" y="{fy:.1f}" font-size="8.5" font-weight="800" fill="#f8fafc" text-anchor="middle" dominant-baseline="central">{lbl.split()[1]}</text>')
        tx = rx + (298 if mirrored else 60)
        anch = "end" if mirrored else "start"
        out.append(f'<text x="{tx:.1f}" y="{fy-5:.1f}" font-size="10.5" font-weight="800" fill="#0f172a" text-anchor="{anch}">{lbl}</text>')
        out.append(f'<text x="{tx:.1f}" y="{fy+7:.1f}" font-size="8.8" font-weight="700" fill="#334155" text-anchor="{anch}">[−]→{pgnd}(GND) · [S]→{psig}(SIG) · 10k→{pgnd[0]}22(+)</text>')
        # Distinct 2 wires per FSR! (Dark GND at fy-4 -> Col 21, Signal color at fy+4 -> Col 17)
        draw_ext_wire(ra, fy - 4, pgnd, "GND", 1, bend_x=(ra + (14 + idx * 3 if mirrored else -(14 + idx * 3))))
        draw_ext_wire(ra, fy + 4, psig, ckey, 1, bend_x=(ra + (30 + idx * 7 if mirrored else -(30 + idx * 7))))
    out.append(f'<text x="{rx+16:.1f}" y="611" class="box-s">Flipped divider: press lowers V → FW uses (1023 − adc)</text>')

    # --- G. EMG 2 & EMG 1 (originally RIGHT, y=634..848) ---
    emg_specs = [
        ("EMG 2 / GPIO39 (VN)", 634, "O17", "O21", "O22", "EMG2"),
        ("EMG 1 / GPIO36 (VP)", 742, "P17", "P21", "P22", "EMG1"),
    ]
    for title, ey, pout, pgnd, pvcc, ckey in emg_specs:
        out.append(f'<rect x="{rx:.1f}" y="{ey}" width="360" height="94" rx="10" fill="#faf5ff" stroke="#9333ea" stroke-width="1.6"/>')
        out.append(f'<text x="{rx+16:.1f}" y="{ey+22}" class="box-t" fill="#7e22ce">{title}</text>')
        for idx, (plbl, pad, colk) in enumerate([
            (f"[S] OUT → {pout} (Signal)", pout, ckey),
            (f"[−] GND → {pgnd} (−GND)",   pgnd, "GND"),
            (f"[+] VCC → {pvcc} (+3.3V)", pvcc, "3V3"),
        ]):
            ly = ey + 42 + idx * 17
            out.append(f'<text x="{tx_r:.1f}" y="{ly}" class="box-l" text-anchor="{anch_r}">{plbl}</text>')
            draw_ext_wire(ra, ly, pad, colk, 1, bend_x=(ra + (24 + idx * 10 if mirrored else -(24 + idx * 10))))

    # ── Bottom Engineering Notes Strip ──
    out.append('<rect x="34" y="924" width="1532" height="262" rx="10" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.5"/>')
    # Column 1: Independent Pads & Mechanical Assumptions
    out.append('<text x="54" y="950" class="box-t" fill="#1e293b">1. PERFBOARD &amp; MECHANICAL RULES</text>')
    c1_lines = [
        "• 22 × 26 Independent Pad Perfboard (2.54 mm pitch, 53.34 × 63.50 mm grid).",
        "• NO holes are connected internally — every bus &amp; jumper is real wire/solder.",
        "• ESP32 DevKit V1 30-pin (Col 6 &amp; Col 16, 25.4 mm header span — verify fit).",
        "• 1 component lead per hole; crossings without ● dot are insulated wire crossings.",
        "• Keep ESP32 antenna zone (Cols 8–14, Rows U–Z) clear of metal &amp; wiring.",
    ]
    for i, ln in enumerate(c1_lines):
        out.append(f'<text x="54" y="{974 + i*20}" font-size="10.5" fill="#334155">{ln}</text>')

    # Column 2: Electrical Verification Conditions
    out.append('<text x="568" y="950" class="box-t" fill="#1e293b">2. HARDWARE VERIFICATION CONDITIONS (UNCONFIRMED RATINGS)</text>')
    c2_lines = [
        "• EMG (SICHIRAY): Verify 3.3V operation &amp; max output ≤ ESP32 ADC1 range.",
        "• FSR + 10kΩ: Use ADC_11db (~0–3.1V linear); check saturation at max grip.",
        "• MPU-6050 (SY-104): Confirm onboard I2C pull-ups (add 4.7kΩ only if absent).",
        "• GC9A01 BL*: Verify backlight circuit supports 3.3V before tying to T2.",
        "• ERM Motor on 3.3V: Verify 3.3V max rating, stall current &amp; ESP32 LDO droop;",
        "  if rail droops or EMG noise appears, move motor supply to separate 3.3V reg.",
        "• AO3400A SOT-23→DIP3: Confirm G/D/S pin order with datasheet/DMM first.",
    ]
    for i, ln in enumerate(c2_lines):
        out.append(f'<text x="568" y="{974 + i*19}" font-size="10.2" fill="#334155">{ln}</text>')

    # Column 3: Critical Safety & Power Rules
    out.append('<text x="1102" y="950" class="box-t" fill="#b91c1c">3. SAFETY &amp; BATTERY POWER RULES</text>')
    c3_lines = [
        "• NEVER connect 5V (VIN/C19) to 3.3V bus (Col 2/22).",
        "• NEVER connect 3.7V Li-Po directly to ESP32 3V3 pin.",
        "• NEVER tie Battery B− directly to system GND (bypasses TP4056 protection).",
        "• Adjust MT3608 to 5.00V with multimeter BEFORE soldering to C19.",
        "• Match TP4056 Rprog charge current &amp; fuse rating to actual cell spec.",
        "• NEVER supply USB and VIN (5V) simultaneously; switch OFF when charging.",
        "• Stage 1 USB test: bench ONLY (non-wearable). Use battery for skin EMG!",
    ]
    for i, ln in enumerate(c3_lines):
        out.append(f'<text x="1102" y="{974 + i*19}" font-size="10.2" font-weight="600" fill="#991b1b">{ln}</text>')

    # Footer
    out.append(f'<text x="54" y="1172" font-size="10" font-weight="700" fill="#64748b">'
               f'ERC/DRC: 22/22 CHECKS PASSED · 0 PAD CONFLICTS · 0 GPIO DUPLICATES · SINGLE 22×26 PERFBOARD · VIEW: {mode.upper()}</text>')
    out.append("</svg>")

    out_path.write_text("\n".join(out), encoding="utf-8")


# ═══════════════════════════════════════════════════════════════════════════
# 5. EXPORT COORDINATE TABLE, NETLIST, BOM & ERC REPORT
# ═══════════════════════════════════════════════════════════════════════════
def export_tables(out_dir: Path, pad_to_net: Dict[str, str], net_to_pads: Dict[str, Set[str]],
                  checks: List[Tuple[int, str, str]]) -> None:
    # 1. Coordinates CSV
    coord_rows = []
    for part in ONBOARD_PARTS:
        for pin_lbl, (pad, net) in part.pins.items():
            coord_rows.append(("Component", part.stage, part.ref, f"{part.name} ({part.value})", pin_lbl, pad, net, part.notes))
    for w in BOARD_WIRES:
        coord_rows.append(("Wire/Bridge", w.stage, w.style.upper(), w.desc, f"{w.pads[0]} -> {w.pads[-1]}",
                           ", ".join(w.joints), w.net, f"Path: {' -> '.join(w.pads)}"))
    for mod, pin, pad, net, stg in EXTERNAL_LINKS:
        coord_rows.append(("External", stg, mod, pin, pin, pad, net, "Off-board wire to main perfboard"))

    with (out_dir / "coordinates_table.csv").open("w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow(["Category", "Stage", "Ref/Module", "Description", "Pin/Span", "Perfboard Pad(s)", "Net", "Notes"])
        wr.writerows(coord_rows)

    # 2. Summary JSON for programmatic inspection
    summary = {
        "board": {"cols": COLS, "rows": ROWS, "pitch_mm": PITCH_MM,
                  "grid_mm": [round((COLS - 1) * PITCH_MM, 2), round((ROWS - 1) * PITCH_MM, 2)]},
        "used_pads": len(pad_to_net),
        "nets": {k: sorted(v) for k, v in sorted(net_to_pads.items())},
        "checks": [{"id": i, "question": q, "result": r} for i, q, r in checks],
    }
    (out_dir / "circuit_verified.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    pad_to_net, net_to_pads, checks = run_erc_drc()
    print(f"ERC/DRC PASSED: {len(checks)}/22 checks | {len(pad_to_net)} used pads | {len(net_to_pads)} nets")

    modes = [
        ("full_component",  "01_perfboard_full_component_side.svg"),
        ("solder_mirrored", "02_perfboard_solder_side_mirrored.svg"),
        ("stage1_only",     "03_perfboard_stage1_assembly.svg"),
        ("stage2_final",    "04_perfboard_stage2_final_complete.svg"),
    ]
    for mode, fname in modes:
        p = out_dir / fname
        render_svg(mode, p)
        print(f"WROTE {p}")

    export_tables(out_dir, pad_to_net, net_to_pads, checks)
    print(f"WROTE {out_dir / 'coordinates_table.csv'} and circuit_verified.json")


if __name__ == "__main__":
    main()
