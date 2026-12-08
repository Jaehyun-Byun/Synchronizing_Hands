"""[1단계] 보정 (실기기): 힘 빼기 3초 → 꽉 쥐기 3.6초 → data/calib/<이름>.json 저장, 바로 사용.

  uv run python -m Hands_WRENCH.steps.step1_calibrate --name 지현_1208

웹 작업대의 '보정' 탭과 같은 일을 한다. 사람이 바뀌거나 장갑·슬리브를 다시 끼면 다시 한다.
"""

from __future__ import annotations

import argparse
import time

from ..hub.core import Hub
from ._common import Events, bar, open_live


def main() -> None:
    ap = argparse.ArgumentParser(description="1단계: 보정")
    ap.add_argument("--name", default="", help="보정 이름 (비우면 calib_월일_시분)")
    args = ap.parse_args()

    hub = Hub()
    open_live(hub)
    events = Events(hub)
    r = hub.calibrate(args.name)
    print(f"보정 시작: {r.get('name')}")
    last = 0.0
    for ev, d in events:
        if ev != "calib":
            continue
        if d.get("msg"):
            print(f"\n▶ {d['msg']}")
        elif time.time() - last > 0.2:
            last = time.time()
            print(f"\r  [{bar(d.get('progress', 0.0))}]", end="", flush=True)
        if d["phase"] == "done":
            p = d["profile"]
            print("\n손끝 쉼/쥠:", p.get("tip_rest"), "/", p.get("tip_grip"))
            print("팔뚝 쉼/쥠:", p.get("fmg_rest"), "/", p.get("fmg_grip"))
            print("근전도 쉼/쥠:", p.get("emg_rest"), "/", p.get("emg_grip"))
            break
        if d["phase"] == "error":
            break
    hub.stop_source()


if __name__ == "__main__":
    main()
