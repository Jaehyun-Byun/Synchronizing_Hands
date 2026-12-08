"""[2단계] 물리 문턱 들여다보기 (실기기): 녹화 전에 센서·문턱이 맞는지 터미널에서 확인.

  uv run python -m Hands_WRENCH.steps.step2_inspect_physics

0.4초마다 한 줄: 쥐었나(손끝·팔뚝·근전도) · 돌렸나(각도·한 축·세기) · v3 확인(쥔 채 각도·왕복·반경) · 결론.
웹 작업대의 '판단 근거' 표와 같은 값이다. 확인할 것:
  - 손 전체로 쥐고 왕복 → 통과,  엄지로만 밀기 → 통과 (손끝 하나만 눌려도)
  - 빈손으로 흔들기 → '빈손 움직임',  드라이버·뚜껑 → '제자리 비틀기' 또는 '여러 축'
"""

from __future__ import annotations

import time

from ..hub.core import Hub
from ._common import Events, open_live


def main() -> None:
    hub = Hub()
    open_live(hub)
    print("끝내려면 Ctrl+C\n")
    print(" 손끝  팔뚝  근전도 |  각도  한축  세기 | 쥔채각 왕복 반경(일치) | 확률  결론")
    last = 0.0
    try:
        for ev, d in Events(hub):
            if ev != "frame" or time.time() - last < 0.4:
                continue
            last = time.time()
            f = d["f"]
            emg = max(f.get("emg1_rms", 0.0), f.get("emg2_rms", 0.0))
            lever = f"{f['lever_cm']:4.1f}({f.get('lever_fit', 0):.2f})" if "lever_cm" in f else "  -       "
            grip_t = f"{f['theta_grip']:5.0f}°" if "theta_grip" in f else "    - "
            print(f" {f['fsr_max']:4.2f}  {f['fmg_mean']:4.2f}  {emg:4.2f}  | {f['theta_deg']:4.0f}°  {f['r_uni']:4.2f} {f['gyro_dom_rms']:4.0f}"
                  f" | {grip_t} {f['zc_omega']:3.0f}  {lever} | {d['ps'] * 100:3.0f}%  "
                  f"{'켜짐 ' if d['state'] else '     '}{d['reason_ko']}")
    except KeyboardInterrupt:
        pass
    finally:
        hub.stop_source()


if __name__ == "__main__":
    main()
