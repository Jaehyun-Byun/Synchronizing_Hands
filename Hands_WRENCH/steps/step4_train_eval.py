"""[4단계] 학습·검증: 녹화들로 Random Forest 를 학습하고, 결과를 보여 준 뒤 바로 사용으로 지정.

  uv run python -m Hands_WRENCH.steps.step4_train_eval                                    # 녹화 전부
  uv run python -m Hands_WRENCH.steps.step4_train_eval --sessions A.jsonl B.jsonl --name 지현_v3 --preset v3

녹화마다 머리말의 보정으로 특징을 다시 계산한다 (engine/dataset.py, 실시간 판단기와 같은 코드).
검증: (클래스, 세부 라벨)마다 마지막 블록을 떼어 검증에만 쓴다 → 같은 블록이 학습·검증에 섞이지 않고,
      렌치 종류마다 학습·검증 둘 다에 들어간다.
저장: data/models/<이름>.pkl + <이름>.json (리포트)
"""

from __future__ import annotations

import argparse

from ..engine import presets
from ..hub.core import Hub
from ._common import Events, bar


def main() -> None:
    ap = argparse.ArgumentParser(description="4단계: 학습·검증")
    ap.add_argument("--sessions", nargs="*", help="data/sessions 의 파일 이름 (비우면 전부)")
    ap.add_argument("--name", default="", help="모델 이름 (비우면 model_월일_시분)")
    ap.add_argument("--preset", default=presets.DEFAULT_PRESET, choices=tuple(presets.PRESETS))
    ap.add_argument("--no-activate", action="store_true", help="학습만 하고 지금 모델은 그대로")
    args = ap.parse_args()

    hub = Hub()
    names = args.sessions or [s["name"] for s in hub.files()["sessions"]]
    if not names:
        print("녹화가 없습니다. 3단계(step3_collect_dataset)를 먼저 하세요.")
        return
    print("녹화:", *names, sep="\n  ")
    events = Events(hub)
    r = hub.train(names, args.name, args.preset, activate=not args.no_activate)
    if not r.get("ok"):
        print(r.get("error"))
        return
    for ev, d in events:
        if ev != "train":
            continue
        if d.get("running"):
            print(f"\r  [{bar(d.get('progress', 0.0))}] {d.get('stage', ''):<60s}", end="", flush=True)
            continue
        if d.get("error"):
            print("\n학습 실패:", d["error"])
        elif d.get("report"):
            rep = d["report"]
            print("\n" + (rep.get("summary") or ""))
            print("저장: data/models/" + d["name"] + ".pkl" + ("" if args.no_activate else "  (지금 모델로 지정)"))
        break


if __name__ == "__main__":
    main()
