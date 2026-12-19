"""Generate an ultra-clear 3-panel closeup of ONE FSR channel (Method 1: K16..K22)."""
from pathlib import Path

W, H = 1400, 1020
OUT = Path(__file__).resolve().parent / "out" / "fsr_single_channel_closeup.svg"

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<defs>
  <style>
    text {{ font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }}
    .h1 {{ font-size: 24px; font-weight: 800; fill: #0f172a; }}
    .h2 {{ font-size: 13px; font-weight: 700; fill: #475569; }}
    .pt {{ font-size: 15px; font-weight: 800; fill: #1e293b; }}
    .ps {{ font-size: 11.5px; font-weight: 600; fill: #64748b; }}
    .lbl {{ font-size: 12px; font-weight: 800; text-anchor: middle; }}
    .sub {{ font-size: 10.5px; font-weight: 600; fill: #475569; text-anchor: middle; }}
    .warn {{ font-size: 11.5px; font-weight: 800; fill: #dc2626; text-anchor: middle; }}
    .ok {{ font-size: 11.5px; font-weight: 800; fill: #0f766e; text-anchor: middle; }}
  </style>
</defs>

<rect x="0" y="0" width="{W}" height="{H}" fill="#f8fafc"/>

<!-- Title -->
<text x="36" y="42" class="h1">FSR 1개 초대형 확대도 — 방법 1 (K행 기준: K16 ~ K22)</text>
<text x="36" y="64" class="h2">핵심: 7개 구멍이 일렬이지만 전기적으로는 딱 3덩어리로 완전히 분리되어 있습니다! (L, M, N행도 100% 동일)</text>

<!-- ═══════════════════════════════════════════════════════════════════════ -->
<!-- PANEL 1: SIDE CROSS-SECTION VIEW (MOST INTUITIVE!) -->
<!-- ═══════════════════════════════════════════════════════════════════════ -->
<rect x="36" y="84" width="1328" height="310" rx="12" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.6"/>
<text x="58" y="112" class="pt">① 옆에서 자른 단면도 (Side View) — 10kΩ 저항이 K21 위로 공중 점프해서 넘어갑니다!</text>
<text x="58" y="130" class="ps">위쪽 = 부품 꽂는 앞면 / 가운데 베이지 = 만능기판 / 아래쪽 = 납땜하는 뒷면</text>

<!-- 7 hole X positions: K16=190, K17=350, K18=510, K19=670, K20=830, K21=990, K22=1150 -->
<!-- Board slab -->
<rect x="110" y="250" width="1130" height="28" rx="4" fill="#e6cfa4" stroke="#b89862" stroke-width="2"/>
<text x="1256" y="268" font-size="11" font-weight="800" fill="#7c5a2b">만능기판</text>

<!-- Drill holes through slab -->
{"".join(f'''
<rect x="{x-7}" y="250" width="14" height="28" fill="#ffffff" stroke="#9e7b43" stroke-width="1.2"/>
<text x="{x}" y="268" font-size="10" font-weight="900" fill="#334155" text-anchor="middle">K{col}</text>
''' for col, x in [(16,190),(17,350),(18,510),(19,670),(20,830),(21,990),(22,1150)])}

<!-- Component 1: ESP32 Pin at K16 -->
<rect x="150" y="152" width="80" height="44" rx="6" fill="#1c2a3a"/>
<text x="190" y="172" font-size="11" font-weight="800" fill="#f8fafc" text-anchor="middle">ESP32</text>
<text x="190" y="187" font-size="10" font-weight="700" fill="#93c5fd" text-anchor="middle">D33 (K16)</text>
<line x1="190" y1="196" x2="190" y2="306" stroke="#d97706" stroke-width="5"/>

<!-- Component 2: FSR SIG Socket at K17 -->
<rect x="322" y="188" width="56" height="58" rx="5" fill="#0d9488" stroke="#115e59" stroke-width="1.8"/>
<text x="350" y="213" font-size="11" font-weight="900" fill="#ffffff" text-anchor="middle">FSR</text>
<text x="350" y="229" font-size="10" font-weight="800" fill="#ccfbf1" text-anchor="middle">소켓(S)</text>
<line x1="350" y1="246" x2="350" y2="306" stroke="#64748b" stroke-width="4.5"/>

<!-- Component 3: FSR GND Socket at K21 (already soldered!) -->
<rect x="960" y="198" width="60" height="48" rx="5" fill="#1e293b" stroke="#0f172a" stroke-width="1.8"/>
<text x="990" y="219" font-size="10.5" font-weight="900" fill="#ffffff" text-anchor="middle">이미 박은</text>
<text x="990" y="234" font-size="10" font-weight="800" fill="#cbd5e1" text-anchor="middle">소켓(−)</text>
<line x1="990" y1="246" x2="990" y2="314" stroke="#64748b" stroke-width="4.5"/>

<!-- FSR sensor loop connecting K17 (S) and K21 (-) -->
<path d="M 350 188 C 350 144, 990 144, 990 198" fill="none" stroke="#0f766e" stroke-width="3" stroke-dasharray="6,4"/>
<rect x="605" y="140" width="130" height="28" rx="14" fill="#0f766e"/>
<text x="670" y="158" font-size="11.5" font-weight="800" fill="#ffffff" text-anchor="middle">FSR 센서 (2가닥)</text>

<!-- Component 4: 10kΩ Resistor arching OVER K19, K20, K21 from K18 to K22! -->
<path d="M 510 306 L 510 182 L 1150 182 L 1150 314" fill="none" stroke="#64748b" stroke-width="4"/>
<rect x="750" y="168" width="160" height="28" rx="8" fill="#f3d5a5" stroke="#7c5a2b" stroke-width="2"/>
<rect x="774" y="169" width="10" height="26" fill="#78350f"/>
<rect x="798" y="169" width="10" height="26" fill="#111827"/>
<rect x="822" y="169" width="10" height="26" fill="#ea580c"/>
<rect x="874" y="169" width="10" height="26" fill="#ca8a04"/>
<text x="830" y="162" font-size="12" font-weight="900" fill="#7c2d12" text-anchor="middle">10kΩ 저항 (K18 → K22)</text>

<!-- Air gap callout between 10kΩ lead and K21 socket -->
<line x1="990" y1="184" x2="990" y2="196" stroke="#dc2626" stroke-width="2" stroke-dasharray="2,2"/>
<text x="1068" y="176" font-size="10.5" font-weight="800" fill="#dc2626">공중으로 넘김 (K21과 비접촉!)</text>

<!-- SOLDER SIDE BRIDGES BELOW SLAB -->
<!-- Island C: K16-K17-K18 solder bridge -->
<rect x="172" y="294" width="356" height="18" rx="9" fill="#0d9488" fill-opacity="0.25" stroke="#0d9488" stroke-width="2.5"/>
<line x1="190" y1="303" x2="510" y2="303" stroke="#0d9488" stroke-width="6" stroke-linecap="round"/>
<text x="350" y="332" class="ok">덩어리 ① : K16—K17—K18 만 납땜으로 연결!</text>
<text x="350" y="348" class="sub">(ESP32 D33 + FSR 신호소켓 + 저항 왼쪽다리)</text>

<!-- Empty gap K19, K20 -->
<text x="750" y="315" class="warn">✕ K19, K20 = 빈 구멍 (납땜 X)</text>
<text x="750" y="332" class="sub">절대 연결하지 않음</text>

<!-- Island B: K21 GND ONLY -->
<circle cx="990" cy="312" r="14" fill="#1e293b"/>
<text x="990" y="316" font-size="11" font-weight="900" fill="#ffffff" text-anchor="middle">−</text>
<text x="990" y="342" class="lbl" fill="#1e293b">덩어리 ② : K21 단독</text>
<text x="990" y="358" class="sub">세로 21열(−GND)만 연결</text>

<!-- Island A: K22 +3.3V ONLY -->
<circle cx="1150" cy="312" r="14" fill="#dc2626"/>
<text x="1150" y="316" font-size="11" font-weight="900" fill="#ffffff" text-anchor="middle">+</text>
<text x="1150" y="342" class="lbl" fill="#dc2626">덩어리 ③ : K22 단독</text>
<text x="1150" y="358" class="sub">세로 22열(+3.3V)+저항다리</text>

<!-- Separation wall between K21 and K22 -->
<line x1="1070" y1="286" x2="1070" y2="365" stroke="#dc2626" stroke-width="2" stroke-dasharray="4,4"/>
<text x="1070" y="381" class="warn">✕ K21↔K22 끊어짐!</text>


<!-- ═══════════════════════════════════════════════════════════════════════ -->
<!-- PANEL 2: BACK / SOLDER SIDE VIEW (MIRRORED: K22 LEFT -> K16 RIGHT) -->
<!-- ═══════════════════════════════════════════════════════════════════════ -->
<rect x="36" y="414" width="1328" height="310" rx="12" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.6"/>
<text x="58" y="442" class="pt">② 뒷면 납땜도 (기판 뒤집어서 볼 때 — 왼쪽이 K22, 오른쪽이 K16)</text>
<text x="58" y="460" class="ps">실제로 인두기 들고 납땜할 때 눈앞에 보이는 그대로의 모양입니다. 빨간 X 표시된 사이는 절대 납이 닿으면 안 됩니다!</text>

<!-- Perfboard strip (back view: cols 22, 21, 20, 19, 18, 17, 16 from left to right) -->
<rect x="110" y="486" width="1130" height="175" rx="10" fill="#dfc596" stroke="#b89862" stroke-width="2"/>

<!-- Vertical bus wires on back: Col 22 (+3.3V RED) at x=210, Col 21 (-GND BLACK) at x=360 -->
<line x1="210" y1="486" x2="210" y2="661" stroke="#dc2626" stroke-width="7"/>
<line x1="360" y1="486" x2="360" y2="661" stroke="#1e293b" stroke-width="7"/>
<text x="210" y="506" font-size="11" font-weight="900" fill="#dc2626" text-anchor="middle">22열 (+3.3V 세로선)</text>
<text x="360" y="506" font-size="11" font-weight="900" fill="#1e293b" text-anchor="middle">21열 (−GND 세로선)</text>

<!-- Horizontal solder bridge ONLY between K18(810) - K17(960) - K16(1110) -->
<line x1="810" y1="575" x2="1110" y2="575" stroke="#0d9488" stroke-width="12" stroke-linecap="round"/>

<!-- 7 mirrored pads -->
{"".join(f'''
<circle cx="{x}" cy="575" r="22" fill="#c9a56b" stroke="#856333" stroke-width="2"/>
<circle cx="{x}" cy="575" r="9" fill="#5c4322"/>
<text x="{x}" y="538" font-size="13" font-weight="900" fill="#1e293b" text-anchor="middle">K{col}</text>
''' for col, x in [(22,210),(21,360),(20,510),(19,660),(18,810),(17,960),(16,1110)])}

<!-- Solder blobs on active pads -->
<circle cx="210" cy="575" r="14" fill="#dc2626" stroke="#ffffff" stroke-width="2"/>
<text x="210" y="579" font-size="12" font-weight="900" fill="#ffffff" text-anchor="middle">+</text>

<circle cx="360" cy="575" r="14" fill="#1e293b" stroke="#ffffff" stroke-width="2"/>
<text x="360" y="579" font-size="12" font-weight="900" fill="#ffffff" text-anchor="middle">−</text>

<circle cx="810" cy="575" r="13" fill="#0d9488" stroke="#ffffff" stroke-width="2"/>
<circle cx="960" cy="575" r="13" fill="#0d9488" stroke="#ffffff" stroke-width="2"/>
<circle cx="1110" cy="575" r="13" fill="#0d9488" stroke="#ffffff" stroke-width="2"/>
<text x="960" y="579" font-size="11" font-weight="900" fill="#ffffff" text-anchor="middle">S</text>

<!-- Big RED X insulation barriers -->
<text x="285" y="581" font-size="22" font-weight="900" fill="#dc2626" text-anchor="middle">✕</text>
<text x="435" y="581" font-size="22" font-weight="900" fill="#dc2626" text-anchor="middle">✕</text>
<text x="735" y="581" font-size="22" font-weight="900" fill="#dc2626" text-anchor="middle">✕</text>

<!-- Pad role labels below pads -->
<text x="210" y="618" class="lbl" fill="#dc2626">저항 오른쪽 다리</text>
<text x="210" y="635" class="sub">(22열 +3.3V에 납땜)</text>

<text x="360" y="618" class="lbl" fill="#1e293b">이미 박은 FSR 소켓</text>
<text x="360" y="635" class="sub">(21열 −GND에 납땜)</text>

<text x="585" y="618" class="warn">빈 구멍 2칸 (비워둠)</text>
<text x="585" y="635" class="sub">납땜·전선 없음</text>

<text x="960" y="618" class="ok">3칸(K18—K17—K16) 일렬 납땜!</text>
<text x="960" y="635" class="sub">저항 왼쪽다리 + FSR 소켓(S) + ESP32 D33</text>

<text x="680" y="696" font-size="13" font-weight="800" fill="#0f172a" text-anchor="middle">
  ※ L행(FSR 1 / D32), M행(FSR 4 / D35), N행(FSR 3 / D34)도 위 그림과 100% 똑같이 3번 더 반복하시면 됩니다!
</text>

<!-- ═══════════════════════════════════════════════════════════════════════ -->
<!-- PANEL 3: EQUIVALENT CIRCUIT & MULTIMETER CHECK -->
<!-- ═══════════════════════════════════════════════════════════════════════ -->
<rect x="36" y="744" width="1328" height="246" rx="12" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.6"/>
<text x="58" y="774" class="pt">③ 전기 회로로 보면 이렇게 깔끔합니다 + 납땜 후 멀티미터 10초 검증법</text>

<!-- Left: Schematic -->
<rect x="58" y="794" width="590" height="174" rx="10" fill="#f0fdfa" stroke="#0d9488" stroke-width="1.5"/>
<text x="80" y="820" font-size="13" font-weight="800" fill="#0f766e">등가 회로 (방법 1 : 상하 반전 분압)</text>
<text x="80" y="852" font-family="Consolas, monospace" font-size="14" font-weight="700" fill="#dc2626">  +3.3V (K22)</text>
<text x="80" y="872" font-family="Consolas, monospace" font-size="14" font-weight="700" fill="#334155">      │</text>
<text x="80" y="892" font-family="Consolas, monospace" font-size="14" font-weight="700" fill="#b45309">   [10kΩ]  (K22 ↔ K18)</text>
<text x="80" y="912" font-family="Consolas, monospace" font-size="14" font-weight="700" fill="#0d9488">      ●━━━━━━━ ESP32 D33 (K16—K17—K18)</text>
<text x="80" y="932" font-family="Consolas, monospace" font-size="14" font-weight="700" fill="#0f766e">   [ FSR ] (K17 ↔ K21)</text>
<text x="80" y="952" font-family="Consolas, monospace" font-size="14" font-weight="700" fill="#1e293b">   −GND  (K21)</text>

<!-- Right: Multimeter verification -->
<rect x="674" y="794" width="668" height="174" rx="10" fill="#fffbeb" stroke="#d97706" stroke-width="1.5"/>
<text x="696" y="820" font-size="13" font-weight="800" fill="#b45309">납땜 끝나고 멀티미터로 딱 3번만 찍어보세요 (전원 끈 상태!)</text>
<text x="696" y="850" font-size="12.5" font-weight="700" fill="#1e293b">1. 도통(삐-) 모드: K16 ↔ K17 ↔ K18 → <tspan fill="#0f766e">삐- 소리 나야 정상!</tspan></text>
<text x="696" y="878" font-size="12.5" font-weight="700" fill="#1e293b">2. 도통(삐-) 모드: K21(−) ↔ K22(+) → <tspan fill="#dc2626">소리 안 나야 정상!</tspan> (나면 쇼트!)</text>
<text x="696" y="906" font-size="12.5" font-weight="700" fill="#1e293b">3. 저항(Ω) 모드 (FSR 뺀 상태): K17 ↔ K22 → <tspan fill="#0f766e">약 10kΩ 나와야 정상!</tspan></text>
<text x="696" y="934" font-size="12.5" font-weight="700" fill="#1e293b">4. FSR 꽂고 전원 ON: 안 누르면 K16 ≈ 3.3V / 꽉 누르면 0V 쪽으로 내려감</text>
<text x="696" y="956" font-size="11.5" font-weight="600" fill="#64748b">   (ESP32 코드에서 1023−값 으로 뒤집어 놓아서 웹에는 누를수록 높게 표시됩니다)</text>

</svg>
"""

OUT.write_text(svg, encoding="utf-8")
print("WROTE", OUT)
