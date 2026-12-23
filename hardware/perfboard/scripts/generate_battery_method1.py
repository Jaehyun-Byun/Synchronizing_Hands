"""Generate a crystal-clear physical illustration of Battery Method 1 (JST legs -> Perfboard 2-pin header)."""
from pathlib import Path

W, H = 1400, 920
OUT = Path(__file__).resolve().parent / "out" / "08_battery_method1_guide.svg"

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<defs><style>
  text {{ font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }}
  .h1 {{ font-size: 24px; font-weight: 800; fill: #0f172a; }}
  .h2 {{ font-size: 13px; font-weight: 700; fill: #475569; }}
  .pt {{ font-size: 15.5px; font-weight: 800; fill: #0f172a; }}
  .ps {{ font-size: 12px; font-weight: 600; fill: #475569; }}
  .lbl {{ font-size: 12.5px; font-weight: 800; text-anchor: middle; }}
</style></defs>

<rect width="{W}" height="{H}" fill="#f8fafc"/>
<text x="36" y="42" class="h1">배터리 방법 1 실물 가이드 — 사이즈 안 맞는 커넥터 1분 해결법</text>
<text x="36" y="64" class="h2">보드 JST 소켓(2.0mm)의 금속 다리 2개에서 선을 빼서, 만능기판(2.54mm) 2핀 헤더에 꽂는 방식입니다. (USB 충전 100% 동일!)</text>

<!-- ═══════════════════════════════════════════════════════════════════════ -->
<!-- LEFT PANEL: STEP 1 — LOLIN32 LITE TOP JST SOCKET CLOSEUP -->
<!-- ═══════════════════════════════════════════════════════════════════════ -->
<rect x="36" y="88" width="640" height="470" rx="14" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.8"/>
<rect x="56" y="106" width="84" height="26" rx="6" fill="#00c853"/>
<text x="98" y="123" font-size="12.5" font-weight="900" fill="#ffffff" text-anchor="middle">STEP 1</text>
<text x="152" y="124" class="pt">LoLin32 Lite 상단 흰색 JST 소켓 금속 다리에 선 2가닥 납땜</text>

<!-- Black LoLin32 Lite Top Portion -->
<rect x="90" y="160" width="460" height="250" rx="14" fill="#18181b" stroke="#09090b" stroke-width="2.5"/>
<!-- Micro-USB left -->
<rect x="128" y="146" width="96" height="52" rx="6" fill="#d4d4d8" stroke="#71717a" stroke-width="2"/>
<text x="176" y="177" font-size="13" font-weight="900" fill="#27272a" text-anchor="middle">Micro-USB</text>
<!-- RST button center -->
<rect x="276" y="168" width="52" height="52" rx="6" fill="#e4e4e7" stroke="#71717a" stroke-width="2"/>
<circle cx="302" cy="194" r="14" fill="#3f3f46"/>
<text x="302" y="236" font-size="11.5" font-weight="800" fill="#e4e4e7" text-anchor="middle">RST</text>

<!-- White JST-PH 2.0mm Socket right -->
<rect x="382" y="150" width="128" height="92" rx="6" fill="#f8fafc" stroke="#94a3b8" stroke-width="2.2"/>
<rect x="398" y="150" width="96" height="24" fill="#e2e8f0"/>
<text x="446" y="198" font-size="13.5" font-weight="900" fill="#334155" text-anchor="middle">흰색 JST 소켓</text>
<text x="446" y="216" font-size="11" font-weight="700" fill="#64748b" text-anchor="middle">(2.0mm)</text>

<!-- The 2 Metal Legs sticking out at the bottom of the white JST socket! -->
<!-- Left leg = (-) -->
<rect x="412" y="242" width="16" height="30" rx="2" fill="#cbd5e1" stroke="#475569" stroke-width="1.8"/>
<circle cx="420" cy="264" r="11" fill="#1e293b" stroke="#39ff14" stroke-width="2.5"/>
<text x="420" y="268" font-size="12" font-weight="900" fill="#ffffff" text-anchor="middle">−</text>
<text x="396" y="294" font-size="14" font-weight="900" fill="#e2e8f0" text-anchor="middle">−</text>

<!-- Right leg = (+) -->
<rect x="466" y="242" width="16" height="30" rx="2" fill="#cbd5e1" stroke="#475569" stroke-width="1.8"/>
<circle cx="474" cy="264" r="11" fill="#dc2626" stroke="#39ff14" stroke-width="2.5"/>
<text x="474" y="268" font-size="12" font-weight="900" fill="#ffffff" text-anchor="middle">+</text>
<text x="498" y="294" font-size="14" font-weight="900" fill="#f87171" text-anchor="middle">+</text>

<!-- Wires coming out of the 2 metal legs going right to Step 2 -->
<path d="M 474 264 L 474 330 L 676 330" fill="none" stroke="#dc2626" stroke-width="6.5" stroke-linecap="round"/>
<path d="M 420 264 L 420 368 L 676 368" fill="none" stroke="#1e293b" stroke-width="6.5" stroke-linecap="round"/>

<text x="580" y="320" font-size="12" font-weight="900" fill="#dc2626" text-anchor="middle">빨간 전선 (+)</text>
<text x="580" y="358" font-size="12" font-weight="900" fill="#1e293b" text-anchor="middle">검은 전선 (−)</text>

<!-- Explanation text inside Panel 1 -->
<text x="64" y="446" font-size="13" font-weight="800" fill="#1e293b">• 흰색 소켓에 억지로 안 꽂고, 소켓 바로 밑에 튀어나온 <tspan fill="#dc2626">금속 다리 2개</tspan>에</text>
<text x="64" y="468" font-size="13" font-weight="800" fill="#1e293b">  전선 2가닥(빨강 +, 검정 −)을 살짝 납땜해서 빼냅니다.</text>
<text x="64" y="498" font-size="12.5" font-weight="800" fill="#dc2626">⚠ 주의: 두 금속 다리 사이가 좁으니 서로 납이 닿지 않게 조심하세요!</text>
<text x="64" y="524" font-size="12" font-weight="700" fill="#64748b">  (아까 사진의 보드 기준: 오른쪽 다리가 [+], 왼쪽 다리가 [−]입니다)</text>


<!-- ═══════════════════════════════════════════════════════════════════════ -->
<!-- RIGHT PANEL: STEP 2 — PERFBOARD 2-PIN HEADER (B14+, B15-) + BATTERY -->
<!-- ═══════════════════════════════════════════════════════════════════════ -->
<rect x="708" y="88" width="656" height="470" rx="14" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.8"/>
<rect x="728" y="106" width="84" height="26" rx="6" fill="#00c853"/>
<text x="770" y="123" font-size="12.5" font-weight="900" fill="#ffffff" text-anchor="middle">STEP 2</text>
<text x="824" y="124" class="pt">만능기판(B14, B15)에 일반 2핀 헤더 달고 배터리 딸깍 꽂기!</text>

<!-- Incoming wires from Step 1 -->
<path d="M 708 330 L 920 330 L 920 392" fill="none" stroke="#dc2626" stroke-width="6.5" stroke-linecap="round"/>
<path d="M 708 368 L 1040 368 L 1040 392" fill="none" stroke="#1e293b" stroke-width="6.5" stroke-linecap="round"/>

<!-- Perfboard slab at bottom of Panel 2 -->
<rect x="790" y="392" width="420" height="36" rx="6" fill="#e6cfa4" stroke="#b89862" stroke-width="2.2"/>
<text x="1224" y="414" font-size="12" font-weight="800" fill="#7c5a2b">만능기판</text>

<!-- Holes B14 (920) & B15 (1040) -->
<rect x="910" y="392" width="20" height="36" fill="#ffffff" stroke="#9e7b43" stroke-width="1.5"/>
<rect x="1030" y="392" width="20" height="36" fill="#ffffff" stroke="#9e7b43" stroke-width="1.5"/>
<text x="920" y="448" font-size="14" font-weight="900" fill="#dc2626" text-anchor="middle">B14 (+)</text>
<text x="1040" y="448" font-size="14" font-weight="900" fill="#1e293b" text-anchor="middle">B15 (−)</text>

<!-- Black 2-pin Male Pin Header sitting in B14 & B15! -->
<rect x="886" y="362" width="188" height="30" rx="4" fill="#1e293b" stroke="#0f172a" stroke-width="2"/>
<text x="980" y="381" font-size="11.5" font-weight="800" fill="#f8fafc" text-anchor="middle">일반 2핀 수(Male) 핀헤더 (2.54mm)</text>
<!-- Two gold/silver upright header pins -->
<rect x="915" y="302" width="10" height="60" rx="2" fill="#eab308" stroke="#a16207" stroke-width="1.4"/>
<rect x="1035" y="302" width="10" height="60" rx="2" fill="#eab308" stroke="#a16207" stroke-width="1.4"/>
<!-- Solder blobs below board -->
<circle cx="920" cy="430" r="9" fill="#dc2626"/>
<circle cx="1040" cy="430" r="9" fill="#1e293b"/>

<!-- Battery 2.54mm Connector plugging straight DOWN onto the 2 upright pins! -->
<rect x="882" y="218" width="196" height="58" rx="6" fill="#f8fafc" stroke="#475569" stroke-width="2.2"/>
<text x="980" y="242" font-size="12.5" font-weight="900" fill="#0f172a" text-anchor="middle">배터리 2.54mm 커넥터</text>
<text x="920" y="264" font-size="12" font-weight="900" fill="#dc2626" text-anchor="middle">빨간선 (+)</text>
<text x="1040" y="264" font-size="12" font-weight="900" fill="#1e293b" text-anchor="middle">검은선 (−)</text>

<!-- Big green plug-in arrow -->
<line x1="980" y1="278" x2="980" y2="316" stroke="#00c853" stroke-width="5"/>
<polygon points="980,326 970,310 990,310" fill="#00c853"/>
<rect x="1095" y="276" width="154" height="32" rx="8" fill="#39ff14" fill-opacity="0.35" stroke="#00c853" stroke-width="2"/>
<text x="1172" y="297" font-size="12.5" font-weight="900" fill="#065f46" text-anchor="middle">딸깍! 그대로 꽂기</text>

<!-- Battery Pack above -->
<rect x="1110" y="150" width="210" height="84" rx="10" fill="#fff7ed" stroke="#ea580c" stroke-width="2.2"/>
<text x="1215" y="182" font-size="14" font-weight="900" fill="#c2410c" text-anchor="middle">3.7V Li-Po 배터리</text>
<text x="1215" y="204" font-size="11.5" font-weight="700" fill="#7c2d12" text-anchor="middle">(30×40mm)</text>
<path d="M 1110 176 L 920 176 L 920 218" fill="none" stroke="#dc2626" stroke-width="5"/>
<path d="M 1110 202 L 1040 202 L 1040 218" fill="none" stroke="#1e293b" stroke-width="5"/>

<text x="734" y="486" font-size="13" font-weight="800" fill="#1e293b">• 만능기판 구멍 간격이 딱 <tspan fill="#0f766e">2.54mm</tspan>라서, 일반 2핀 핀헤더를 꽂으면</text>
<text x="734" y="508" font-size="13" font-weight="800" fill="#1e293b">  2.54mm 배터리 커넥터가 변환 젠더 없이 바로 쏙 꽂힙니다!</text>
<text x="734" y="534" font-size="12.5" font-weight="800" fill="#dc2626">⚠ 팁: 기판 B14 옆에 매직으로 크게 [+] 표시해 두면 거꾸로 꽂을 일 0!</text>


<!-- ═══════════════════════════════════════════════════════════════════════ -->
<!-- BOTTOM PANEL: SUMMARY & CHARGING FLOW -->
<!-- ═══════════════════════════════════════════════════════════════════════ -->
<rect x="36" y="582" width="1328" height="304" rx="14" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.8"/>
<text x="60" y="618" class="pt">STEP 3 — 이렇게 해두면 사용법 &amp; 충전법이 엄청 간단해집니다!</text>

<rect x="60" y="640" width="404" height="218" rx="10" fill="#f0fdf4" stroke="#00c853" stroke-width="1.8"/>
<text x="80" y="672" font-size="14" font-weight="900" fill="#065f46">1. 무선으로 쓸 때</text>
<text x="80" y="704" font-size="13" font-weight="700" fill="#1e293b">• USB 케이블을 뺍니다.</text>
<text x="80" y="732" font-size="13" font-weight="700" fill="#1e293b">• 배터리 커넥터를 <tspan fill="#dc2626">B14(+)</tspan> / <tspan fill="#1e293b">B15(−)</tspan>에 꽂습니다.</text>
<text x="80" y="760" font-size="13" font-weight="700" fill="#1e293b">• 꽂는 즉시 전원 ON → Wi-Fi 자동 전송!</text>
<text x="80" y="796" font-size="12.5" font-weight="800" fill="#047857">• 끌 때는 B14–B15에서 커넥터만 뽑으면 끝!</text>

<rect x="496" y="640" width="404" height="218" rx="10" fill="#eff6ff" stroke="#2563eb" stroke-width="1.8"/>
<text x="516" y="672" font-size="14" font-weight="900" fill="#1d4ed8">2. 배터리 충전할 때</text>
<text x="516" y="704" font-size="13" font-weight="700" fill="#1e293b">• 배터리가 <tspan fill="#1d4ed8">B14–B15에 꽂힌 상태</tspan>에서</text>
<text x="516" y="732" font-size="13" font-weight="700" fill="#1e293b">• LoLin32 Lite에 <tspan fill="#1d4ed8">Micro-USB만 꽂으면 자동 충전!</tspan></text>
<text x="516" y="760" font-size="13" font-weight="700" fill="#1e293b">  (보드 내장 TP4054 충전칩이 알아서 충전)</text>
<text x="516" y="796" font-size="12.5" font-weight="800" fill="#dc2626">⚠ 충전 중에는 절대 팔에 착용하지 마세요!</text>

<rect x="932" y="640" width="404" height="218" rx="10" fill="#fef2f2" stroke="#dc2626" stroke-width="1.8"/>
<text x="952" y="672" font-size="14" font-weight="900" fill="#b91c1c">3. 혹시 배터리 커넥터가 더 작다면(1.25mm)?</text>
<text x="952" y="704" font-size="13" font-weight="700" fill="#1e293b">• 2.54mm 핀헤더에 안 꽂히므로:</text>
<text x="952" y="732" font-size="13" font-weight="700" fill="#1e293b">  배터리 선을 <tspan fill="#dc2626">한 가닥씩 따로</tspan> 잘라서</text>
<text x="952" y="760" font-size="13" font-weight="700" fill="#1e293b">  빨강→B14(+), 검정→B15(−)에 직접 납땜하거나</text>
<text x="952" y="788" font-size="13" font-weight="700" fill="#1e293b">  `JST-PH 2.0mm 2핀` 커넥터를 사서 교체하세요.</text>
<text x="952" y="822" font-size="12" font-weight="900" fill="#dc2626">⚠ 절대 빨간선·검은선을 가위로 동시 절단 금지!</text>

</svg>"""

OUT.write_text(svg, encoding="utf-8")
print("WROTE", OUT)
