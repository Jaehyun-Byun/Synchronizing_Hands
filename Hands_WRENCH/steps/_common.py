"""단계 스크립트 공통: 웹 화면 없이 허브(hub.core.Hub)를 터미널에서 쓰기.

웹 작업대와 단계 스크립트는 같은 Hub 함수를 부른다 → 같은 data/ 구조, 같은 결과.
"""

from __future__ import annotations

import json
import queue
import sys
import time
from typing import Iterator, Optional, Tuple

from ..hub.core import Hub


class Events:
    """허브 이벤트 받기. 만드는 순간부터 받으므로, 일을 시키기 전에 만든다."""

    def __init__(self, hub: Hub) -> None:
        self.hub = hub
        self.q = hub.bus.subscribe()

    def __iter__(self) -> Iterator[Tuple[Optional[str], Optional[dict]]]:
        try:
            while True:
                try:
                    msg = self.q.get(timeout=0.3)
                except queue.Empty:
                    yield None, None
                    continue
                ev, data = None, None
                for line in msg.splitlines():
                    if line.startswith("event: "):
                        ev = line[7:]
                    elif line.startswith("data: "):
                        data = json.loads(line[6:])
                yield ev, data
        finally:
            self.hub.bus.unsubscribe(self.q)


def open_live(hub: Hub, wait_s: float = 15.0) -> None:
    """숙련자 Pico(UDP 6100) 입력을 켜고 첫 패킷을 기다린다. 안 되면 이유를 말하고 끝낸다."""
    r = hub.set_source("live")
    if not r.get("ok"):
        print("입력을 열 수 없습니다:", r.get("error"))
        print("→ 웹 작업대(python -m Hands_WRENCH.hub)가 켜져 있으면 끄거나, 웹에서 같은 일을 하세요.")
        sys.exit(1)
    print("숙련자 Pico 신호를 기다립니다 (UDP 6100) ...")
    t0 = time.time()
    while hub.stale:
        if time.time() - t0 > wait_s:
            print(f"{wait_s:.0f}초 동안 신호가 없습니다. Pico 전원·Wi-Fi·같은 공유기인지 확인하세요.")
            hub.stop_source()
            sys.exit(1)
        time.sleep(0.2)
    print("신호 받음.")


def bar(x: float, width: int = 24) -> str:
    n = int(max(0.0, min(1.0, x)) * width)
    return "█" * n + "·" * (width - n)
