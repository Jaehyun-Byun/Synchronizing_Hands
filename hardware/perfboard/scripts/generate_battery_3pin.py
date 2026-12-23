"""Generate a clear wiring diagram for direct-soldering a 3-pin/3-wire Li-Po battery + 3-pin switch to LoLin32 Lite."""
from pathlib import Path

W, H = 1400, 820
OUT = Path(__file__).resolve().parent / "out" / "10_battery_3pin_direct_solder.svg"

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<defs>
  <linearGradient id="lipo" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="#e2e8f0"/><stop offset="50%" stop-color="#cbd5e1"/><stop offset="100%" stop-color="#94a3b8"/>
  </linearGradient>
  <style>
    text {{ font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }}
    .h1 {{ font-size: 24px; font-weight: 800; fill: #0f172a; }}
    .h2 {{ font-size: 13px; font-weight: 700; fill: #475569; }}
    .pt {{ font-size: 15.5px; font-weight: 800; fill: #0f172a; }}
    .cap {{ font-size: 13px; font-weight: 700; fill: #1e293b; }}
    .warn {{ font-size: 12.5px; font-weight: 900; fill: #dc2626; }}
  </style>
</defs>

<rect width="{W}" height="{H}" fill="#f8fafc"/>
<text x="36" y="42" class="h1">3핀(3선) 리튬이온 배터리 ↔ 3핀 스위치 ↔ LoLin32 Lite 직접 납땜 배선도</text>
<text x="36" y="64" class="h2">배터리 가운데 선(노랑/흰색 NTC 온도선)은 안 쓰고 절연 마감! 빨강(+)과 검정(−) 2가닥만 연결합니다.</text>

<!-- MAIN WIRING CANVAS -->
<rect x="36" y="88" width="1328" height="446" rx="14" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.8"/>

<!-- 1. LEFT: 3-Wire Li-Po Battery -->
<rect x="76" y="168" width="210" height="270" rx="14" fill="url(#lipo)" stroke="#64748b" stroke-width="2.4"/>
<rect x="76" y="168" width="210" height="32" rx="6" fill="#f59e0b" fill-opacity="0.75"/>
<text x="181" y="294" font-size="20" font-weight="900" fill="#1e293b" text-anchor="middle">3.7V Li-Po</text>
<text x="181" y="322" font-size="15" font-weight="800" fill="#475569" text-anchor="middle">1000mAh (3선)</text>
<text x="181" y="352" font-size="12" font-weight="700" fill="#64748b" text-anchor="middle">보호회로 PCM 내장</text>

<!-- 3 Wires exiting right side of battery -->
<!-- Wire 1: RED (+) -> to Switch Middle Pin -->
<line x1="286" y1="226" x2="564" y2="226" stroke="#dc2626" stroke-width="6.5" stroke-linecap="round"/>
<text x="415" y="214" font-size="13" font-weight="900" fill="#dc2626" text-anchor="middle">① 빨간선 (+) → 스위치 가운데 핀</text>

<!-- Wire 2: YELLOW / WHITE (NTC / Thermistor) -> NOT CONNECTED! -->
<line x1="286" y1="304" x2="430" y2="304" stroke="#eab308" stroke-width="6" stroke-linecap="round"/>
<rect x="424" y="292" width="44" height="24" rx="5" fill="#1e293b"/>
<text x="446" y="308" font-size="10.5" font-weight="900" fill="#fef08a" text-anchor="middle">절연</text>
<text x="412" y="336" font-size="12" font-weight="900" fill="#b45309" text-anchor="middle">② 노랑/흰선 (온도센서 NTC)</text>
<text x="412" y="354" font-size="11.5" font-weight="700" fill="#64748b" text-anchor="middle">연결 안 함! 끝만 테이프로 감아둠</text>

<!-- 2. CENTER: 3-Pin Slide Switch (SW1 on perfboard B14-B16 or inline) -->
<rect x="520" y="132" width="246" height="154" rx="12" fill="#f0fdf4" stroke="#00c853" stroke-width="2.2"/>
<text x="643" y="158" font-size="14" font-weight="900" fill="#065f46" text-anchor="middle">3핀 슬라이드 스위치 (SW1)</text>
<text x="643" y="176" font-size="11.5" font-weight="700" fill="#047857" text-anchor="middle">(스위치 없이 직결 시 생략 가능)</text>

<!-- Switch body + 3 pins -->
<rect x="556" y="192" width="174" height="44" rx="6" fill="#334155" stroke="#0f172a" stroke-width="2"/>
<rect x="580" y="182" width="38" height="12" rx="3" fill="#00c853"/>
<text x="643" y="218" font-size="11.5" font-weight="800" fill="#f8fafc" text-anchor="middle">ON  ◀ ── ▶  OFF</text>

<!-- 3 Pins of Switch -->
<circle cx="580" cy="252" r="11" fill="#dc2626" stroke="#fff" stroke-width="2"/>
<text x="580" y="276" font-size="10.5" font-weight="900" fill="#dc2626" text-anchor="middle">B14(출력)</text>
<circle cx="643" cy="252" r="11" fill="#dc2626" stroke="#fff" stroke-width="2"/>
<text x="643" y="276" font-size="10.5" font-weight="900" fill="#dc2626" text-anchor="middle">B15(가운데)</text>
<circle cx="706" cy="252" r="11" fill="#94a3b8" stroke="#fff" stroke-width="2"/>
<text x="706" y="276" font-size="10.5" font-weight="800" fill="#64748b" text-anchor="middle">B16(비움)</text>

<!-- 3. RIGHT: LoLin32 Lite Top JST-PH Socket (drawn BEFORE final wires so wires are 100% visible!) -->
<rect x="950" y="134" width="376" height="226" rx="14" fill="#18181b" stroke="#09090b" stroke-width="2.4"/>
<rect x="972" y="122" width="84" height="44" rx="5" fill="#d4d4d8" stroke="#71717a" stroke-width="2"/>
<text x="1014" y="148" font-size="11.5" font-weight="900" fill="#27272a" text-anchor="middle">Micro-USB</text>
<rect x="1080" y="142" width="40" height="40" rx="5" fill="#e4e4e7"/>
<circle cx="1100" cy="162" r="11" fill="#3f3f46"/>
<text x="1100" y="196" font-size="10.5" font-weight="800" fill="#e4e4e7" text-anchor="middle">RST</text>

<!-- White JST-PH Socket -->
<rect x="1024" y="216" width="144" height="80" rx="6" fill="#f8fafc" stroke="#00c853" stroke-width="2.5"/>
<text x="1096" y="252" font-size="13" font-weight="900" fill="#0f172a" text-anchor="middle">LoLin32 Lite</text>
<text x="1096" y="272" font-size="11.5" font-weight="800" fill="#475569" text-anchor="middle">흰색 JST 소켓</text>

<!-- Wires drawn ON TOP -->
<path d="M 564 226 L 643 226 L 643 241" fill="none" stroke="#dc2626" stroke-width="6" stroke-linecap="round"/>
<path d="M 580 263 L 580 378 L 1134 378 L 1134 328" fill="none" stroke="#dc2626" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round"/>
<text x="845" y="366" font-size="12.5" font-weight="900" fill="#dc2626" text-anchor="middle">스위치 출력 (+) → LoLin32 JST 오른쪽 다리 [+] 납땜!</text>

<path d="M 286 426 L 1056 426 L 1056 328" fill="none" stroke="#1e293b" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round"/>
<text x="670" y="414" font-size="12.5" font-weight="900" fill="#1e293b" text-anchor="middle">③ 검은선 (−) → 스위치 거치지 않고 LoLin32 JST 왼쪽 다리 [−] 직결!</text>

<!-- 2 Metal Legs at bottom of JST socket -->
<rect x="1048" y="296" width="16" height="30" rx="2" fill="#cbd5e1" stroke="#475569" stroke-width="1.8"/>
<circle cx="1056" cy="326" r="12" fill="#1e293b" stroke="#39ff14" stroke-width="2.5"/>
<text x="1056" y="330" font-size="13" font-weight="900" fill="#fff" text-anchor="middle">−</text>

<rect x="1126" y="296" width="16" height="30" rx="2" fill="#cbd5e1" stroke="#475569" stroke-width="1.8"/>
<circle cx="1134" cy="326" r="12" fill="#dc2626" stroke="#39ff14" stroke-width="2.5"/>
<text x="1134" y="330" font-size="13" font-weight="900" fill="#fff" text-anchor="middle">+</text>

<text x="1252" y="246" font-size="13" font-weight="900" fill="#39ff14" text-anchor="middle">내장 충전칩</text>
<text x="1252" y="266" font-size="11.5" font-weight="700" fill="#cbd5e1" text-anchor="middle">USB 꽂으면</text>
<text x="1252" y="284" font-size="11.5" font-weight="700" fill="#cbd5e1" text-anchor="middle">자동 충전!</text>

<!-- BOTTOM CHECKLIST -->
<rect x="36" y="554" width="1328" height="234" rx="14" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.8"/>
<text x="60" y="588" class="pt">납땜 순서 &amp; 안전 체크 (딱 4가지만 지키세요!)</text>
<text x="60" y="622" class="cap">1. <tspan fill="#b45309" font-weight="900">노란선(또는 흰선, 가운데 선)</tspan>이 있는 3선 배터리라면 → 그 선은 온도센서(NTC)이므로 <tspan font-weight="900">끝을 절연테이프로 감아두고 연결하지 마세요!</tspan></text>
<text x="60" y="654" class="cap">2. <tspan fill="#dc2626" font-weight="900">빨간선(+)</tspan> 먼저 자르기 → 스위치 가운데 핀(`B15`) → 스위치 옆 핀(`B14`) → LoLin32 JST <tspan fill="#dc2626" font-weight="900">오른쪽 금속 다리(+)</tspan> 납땜. *(스위치 안 쓰면 바로 직결)*</text>
<text x="60" y="686" class="cap">3. <tspan fill="#1e293b" font-weight="900">검은선(−)</tspan> 자르기 → LoLin32 JST <tspan fill="#1e293b" font-weight="900">왼쪽 금속 다리(−)</tspan> 바로 납땜. *(두 금속 다리 사이에 납 닿지 않게 주의!)*</text>
<text x="60" y="722" class="warn">4. ⚠ 충전할 때: 스위치를 ON으로 켠 상태에서 Micro-USB 연결 → 자동 충전! (충전 중 착용 금지 / 피부 EMG 측정 시 반드시 USB 분리!)</text>
<text x="60" y="754" font-size="12" font-weight="700" fill="#64748b">※ 만약 기존에 2핀 배터리(빨강·검정) + 3핀 스위치만 쓰시는 경우에도 1번만 무시하고 2~4번 그대로 하시면 100% 동일합니다.</text>
</svg>"""

OUT.write_text(svg, encoding="utf-8")
print("WROTE", OUT)
