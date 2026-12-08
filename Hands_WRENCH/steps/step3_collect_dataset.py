"""[3단계] 학습용 녹화 (실기기): 숫자 키로 지금 하는 동작을 표시하며 원시 패킷(50 Hz)을 그대로 저장.

  uv run python -m Hands_WRENCH.steps.step3_collect_dataset --name 지현_렌치

저장: data/sessions/<시각>_<이름>.jsonl  (첫 줄 = 머리말: 보정 이름·프리셋, 그다음 패킷마다 한 줄 + 라벨)
특징은 저장하지 않는다. 학습할 때(4단계) 녹화를 판단기와 똑같이 흘려서 계산하므로,
프리셋·특징이 바뀌어도 다시 녹화할 필요가 없다.

키 (config.RECORD_LABELS, 웹 작업대와 같음):
  1 쉬기 · 2 렌치(손 전체 왕복) · 3 렌치(엄지 밀기) · 4 렌치(한 방향+다시 잡기) · 5 육각렌치
  6 쥐고 가만히·누르기 · 7 빈손 흔들기 · 8 다른 공구 · 9 헷갈리는 비틀기(뚜껑·판 옮기기)
  0 또는 스페이스 = 멈춤(라벨 없음, 녹화는 계속) · q = 저장하고 끝
요령: 동작마다 20~30초씩 2~3번 끊어서. 키를 누른 뒤 1.5초와 블록 끝 0.5초는 학습에서 자동으로 뺀다.
"""

from __future__ import annotations

import argparse
import msvcrt
import time

from ..config import RECORD_LABELS
from ..hub.core import Hub
from ._common import open_live

KEYS = {k: (lab, sub, ko) for k, lab, sub, ko in RECORD_LABELS}


def main() -> None:
    ap = argparse.ArgumentParser(description="3단계: 학습용 녹화")
    ap.add_argument("--name", default="", help="녹화 이름")
    args = ap.parse_args()

    hub = Hub()
    if not hub.active.get("calib"):
        print("보정이 없습니다. 1단계(step1_calibrate)를 먼저 하세요.")
        return
    print(f"보정: {hub.active['calib']} · 프리셋: {hub.preset.name}")
    open_live(hub)
    r = hub.record_start(args.name)
    if not r.get("ok"):
        print(r.get("error"))
        return
    print(f"녹화 시작: data/sessions/{r['file']}")
    print("  " + "  ".join(f"[{k}] {ko}" for k, (_, _, ko) in KEYS.items()))
    print("  [0/스페이스] 멈춤   [q] 저장하고 끝\n")
    current = "멈춤"
    try:
        while True:
            if msvcrt.kbhit():
                ch = msvcrt.getwch().lower()
                if ch == "q":
                    break
                if ch in ("0", " "):
                    hub.record_label(None)
                    current = "멈춤"
                elif ch in KEYS:
                    lab, sub, ko = KEYS[ch]
                    hub.record_label(lab, sub)
                    current = ko
            info = hub._rec_info() or {}
            per = " · ".join(f"{k} {v:.0f}s" for k, v in (info.get("label_s") or {}).items())
            sig = "신호 끊김!" if hub.stale else ""
            print(f"\r  {info.get('seconds', 0):6.0f}초  지금: {current:<22s} {per}  {sig}   ", end="", flush=True)
            time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    finally:
        r = hub.record_stop()
        hub.stop_source()
        if r.get("ok"):
            print(f"\n\n저장: data/sessions/{r['file']} ({r['seconds']:.0f}초)")
            print("라벨별:", r.get("label_s"))


if __name__ == "__main__":
    main()
