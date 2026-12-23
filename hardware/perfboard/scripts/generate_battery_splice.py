"""Generate a realistic 3-step visual guide for splicing a 1.25mm Li-Po wire to female DuPont jumpers."""
from pathlib import Path

W, H = 1440, 620
OUT = Path(__file__).resolve().parent / "out" / "09_battery_splice_3step.svg"

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<defs>
  <linearGradient id="lipo" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="#e2e8f0"/><stop offset="50%" stop-color="#cbd5e1"/><stop offset="100%" stop-color="#94a3b8"/>
  </linearGradient>
  <linearGradient id="copper" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="#d97706"/><stop offset="50%" stop-color="#f59e0b"/><stop offset="100%" stop-color="#b45309"/>
  </linearGradient>
  <style>
    text {{ font-family: 'Segoe UI', 'Malgun Gothic', Arial, sans-serif; }}
    .h1 {{ font-size: 22px; font-weight: 800; fill: #0f172a; }}
    .h2 {{ font-size: 12.5px; font-weight: 700; fill: #475569; }}
    .st {{ font-size: 14.5px; font-weight: 900; fill: #0f172a; }}
    .cap {{ font-size: 12px; font-weight: 700; fill: #334155; }}
    .warn {{ font-size: 12px; font-weight: 900; fill: #dc2626; }}
  </style>
</defs>

<rect width="{W}" height="{H}" fill="#f8fafc"/>
<text x="34" y="40" class="h1">1.25mm 배터리 커넥터 → 암(Female) 듀폰 점퍼선 교체 3단계</text>
<text x="34" y="62" class="h2">⚠ 핵심 원칙: 절대로 빨간선과 검은선을 동시에 자르지 말고, 한 가닥씩 잘라서 바로 절연하세요!</text>

<!-- ═══════════════ STEP 1 ═══════════════ -->
<rect x="34" y="84" width="440" height="500" rx="14" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.8"/>
<rect x="54" y="102" width="76" height="24" rx="6" fill="#dc2626"/>
<text x="92" y="118" font-size="12" font-weight="900" fill="#fff" text-anchor="middle">STEP 1</text>
<text x="142" y="119" class="st">빨간선만 1가닥 먼저 자르기</text>

<!-- Silver Li-Po Battery -->
<rect x="64" y="210" width="120" height="164" rx="10" fill="url(#lipo)" stroke="#64748b" stroke-width="2"/>
<rect x="64" y="210" width="120" height="22" rx="4" fill="#f59e0b" fill-opacity="0.72"/>
<text x="124" y="295" font-size="13" font-weight="900" fill="#334155" text-anchor="middle">3.7V</text>
<text x="124" y="314" font-size="12" font-weight="800" fill="#475569" text-anchor="middle">1000mAh</text>

<!-- Black wire STILL INTACT going to tiny 1.25mm connector -->
<path d="M 102 210 L 102 152 L 244 152" fill="none" stroke="#1e293b" stroke-width="5.5" stroke-linecap="round"/>
<rect x="242" y="142" width="28" height="22" rx="3" fill="#f1f5f9" stroke="#64748b" stroke-width="1.6"/>
<text x="256" y="135" font-size="10" font-weight="800" fill="#64748b" text-anchor="middle">1.25mm</text>
<text x="172" y="144" font-size="10.5" font-weight="800" fill="#1e293b" text-anchor="middle">검은선 그대로 둠!</text>

<!-- Red wire CUT and stripped 5mm copper -->
<path d="M 146 210 L 146 250 L 238 250" fill="none" stroke="#dc2626" stroke-width="5.5" stroke-linecap="round"/>
<rect x="238" y="246.5" width="24" height="7" rx="2" fill="url(#copper)"/>
<text x="250" y="236" font-size="10.5" font-weight="800" fill="#b45309" text-anchor="middle">구리선 5mm</text>

<!-- Female DuPont jumper wire (cut half, stripped copper on left, black square female socket on right) -->
<rect x="294" y="246.5" width="24" height="7" rx="2" fill="url(#copper)"/>
<line x1="318" y1="250" x2="392" y2="250" stroke="#dc2626" stroke-width="5.5"/>
<rect x="392" y="238" width="54" height="24" rx="3" fill="#18181b" stroke="#09090b" stroke-width="1.5"/>
<rect x="438" y="244" width="8" height="12" fill="#475569"/>
<text x="419" y="254" font-size="9.5" font-weight="900" fill="#f8fafc" text-anchor="middle">암(F)</text>
<text x="372" y="280" font-size="11" font-weight="800" fill="#1e293b" text-anchor="middle">굴러다니는 암 점퍼선</text>
<text x="372" y="295" font-size="10" font-weight="700" fill="#64748b" text-anchor="middle">(반 잘라서 피복 5mm 벗김)</text>

<text x="58" y="424" class="cap">1. 배터리 빨간선만 커넥터 앞에서 자릅니다.</text>
<text x="58" y="450" class="cap">2. 빨간선 끝과 암(Female) 점퍼선 끝의 피복을</text>
<text x="58" y="472" class="cap">   약 5mm 정도 벗겨 구리선을 노출합니다.</text>
<text x="58" y="510" class="warn">⚠ 검은선은 아직 자르지 말고 멀리 치워두세요!</text>

<!-- ═══════════════ STEP 2 ═══════════════ -->
<rect x="500" y="84" width="440" height="500" rx="14" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.8"/>
<rect x="520" y="102" width="76" height="24" rx="6" fill="#ea580c"/>
<text x="558" y="118" font-size="12" font-weight="900" fill="#fff" text-anchor="middle">STEP 2</text>
<text x="608" y="119" class="st">배배 꼬아 납땜 + 절연테이프 감기</text>

<!-- Battery -->
<rect x="530" y="210" width="120" height="164" rx="10" fill="url(#lipo)" stroke="#64748b" stroke-width="2"/>
<rect x="530" y="210" width="120" height="22" rx="4" fill="#f59e0b" fill-opacity="0.72"/>
<text x="590" y="295" font-size="13" font-weight="900" fill="#334155" text-anchor="middle">3.7V</text>
<text x="590" y="314" font-size="12" font-weight="800" fill="#475569" text-anchor="middle">1000mAh</text>

<!-- Black still intact -->
<path d="M 568 210 L 568 152 L 690 152" fill="none" stroke="#1e293b" stroke-width="5.5" stroke-linecap="round"/>
<rect x="688" y="142" width="28" height="22" rx="3" fill="#f1f5f9" stroke="#64748b" stroke-width="1.6"/>

<!-- Red wire spliced & soldered -->
<path d="M 612 210 L 612 250 L 716 250" fill="none" stroke="#dc2626" stroke-width="5.5" stroke-linecap="round"/>
<line x1="764" y1="250" x2="858" y2="250" stroke="#dc2626" stroke-width="5.5"/>
<!-- Shiny soldered splice -->
<rect x="714" y="242" width="52" height="16" rx="8" fill="#cbd5e1" stroke="#475569" stroke-width="1.8"/>
<text x="740" y="232" font-size="11" font-weight="900" fill="#0f766e" text-anchor="middle">꼬아서 납땜!</text>
<!-- Electrical tape wrap below showing wrapping action -->
<rect x="706" y="294" width="68" height="22" rx="5" fill="#1e293b" stroke="#0f172a" stroke-width="1.5"/>
<text x="740" y="309" font-size="10" font-weight="800" fill="#f8fafc" text-anchor="middle">절연테이프</text>
<line x1="740" y1="292" x2="740" y2="264" stroke="#0f766e" stroke-width="3"/>
<polygon points="740,258 734,268 746,268" fill="#0f766e"/>

<!-- Female DuPont end -->
<rect x="858" y="238" width="54" height="24" rx="3" fill="#18181b" stroke="#09090b" stroke-width="1.5"/>
<text x="885" y="254" font-size="9.5" font-weight="900" fill="#f8fafc" text-anchor="middle">암(F)</text>

<text x="524" y="424" class="cap">1. 벗긴 두 구리선을 서로 단단히 꼬아줍니다.</text>
<text x="524" y="450" class="cap">2. 납을 살짝 먹여 안 빠지게 고정합니다.</text>
<text x="524" y="476" class="cap">3. 구리선이 1mm도 안 보이게 <tspan fill="#0f766e" font-weight="900">절연테이프</tspan> 또는</text>
<text x="524" y="498" class="cap">   <tspan fill="#0f766e" font-weight="900">수축튜브</tspan>로 꼼꼼히 감쌉니다.</text>

<!-- ═══════════════ STEP 3 ═══════════════ -->
<rect x="966" y="84" width="440" height="500" rx="14" fill="#ffffff" stroke="#00c853" stroke-width="2.2"/>
<rect x="986" y="102" width="76" height="24" rx="6" fill="#00c853"/>
<text x="1024" y="118" font-size="12" font-weight="900" fill="#fff" text-anchor="middle">STEP 3</text>
<text x="1074" y="119" class="st">검은선도 똑같이 완료 → B14/B15 꽂기!</text>

<!-- Battery -->
<rect x="996" y="210" width="120" height="164" rx="10" fill="url(#lipo)" stroke="#64748b" stroke-width="2"/>
<rect x="996" y="210" width="120" height="22" rx="4" fill="#f59e0b" fill-opacity="0.72"/>
<text x="1056" y="295" font-size="13" font-weight="900" fill="#334155" text-anchor="middle">3.7V</text>
<text x="1056" y="314" font-size="12" font-weight="800" fill="#475569" text-anchor="middle">1000mAh</text>

<!-- Completed RED wire with black tape + female DuPont -->
<path d="M 1078 210 L 1078 242 L 1310 242" fill="none" stroke="#dc2626" stroke-width="5.5" stroke-linecap="round"/>
<rect x="1162" y="232" width="60" height="20" rx="5" fill="#1e293b"/>
<text x="1192" y="246" font-size="9" font-weight="800" fill="#e2e8f0" text-anchor="middle">절연 완료</text>
<rect x="1310" y="230" width="64" height="24" rx="3" fill="#18181b"/>
<text x="1342" y="246" font-size="10" font-weight="900" fill="#f87171" text-anchor="middle">암(F) +</text>

<!-- Completed BLACK wire with black tape + female DuPont -->
<path d="M 1034 210 L 1034 176 L 1140 176 L 1140 292 L 1310 292" fill="none" stroke="#1e293b" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/>
<rect x="1162" y="282" width="60" height="20" rx="5" fill="#1e293b"/>
<text x="1192" y="296" font-size="9" font-weight="800" fill="#e2e8f0" text-anchor="middle">절연 완료</text>
<rect x="1310" y="280" width="64" height="24" rx="3" fill="#18181b"/>
<text x="1342" y="296" font-size="10" font-weight="900" fill="#cbd5e1" text-anchor="middle">암(F) −</text>

<text x="990" y="424" class="cap">1. 빨간선 절연이 완전히 끝난 뒤, 검은선도</text>
<text x="990" y="448" class="cap">   똑같이 잘라서 암 점퍼선 이어주고 절연합니다.</text>
<text x="990" y="482" font-size="13" font-weight="900" fill="#065f46">2. 완성된 암(F) 2개를 만능기판 2핀 헤더에 꽂기:</text>
<text x="990" y="508" font-size="13" font-weight="900" fill="#dc2626">   • 빨간선 암(F) → B14 (+)</text>
<text x="990" y="534" font-size="13" font-weight="900" fill="#1e293b">   • 검은선 암(F) → B15 (−)</text>

</svg>"""

OUT.write_text(svg, encoding="utf-8")
print("WROTE", OUT)
