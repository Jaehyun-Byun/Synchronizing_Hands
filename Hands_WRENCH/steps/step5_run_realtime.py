"""[5단계] 실시간 판단 → 보조자 화면: 허브를 실기기 입력으로 켠다 (웹 작업대도 같이 뜬다).

  uv run python -m Hands_WRENCH.steps.step5_run_realtime [--open] [--port 8765]

다음과 같다: uv run python -m Hands_WRENCH.hub --source live
지금 쓰는 프리셋·보정·모델은 data/active.json (웹 '파일' 탭이나 1·4단계가 정한다).
녹화를 다시 돌려 보려면 웹 '파일' 탭의 '재생'을 쓴다.
"""

from __future__ import annotations

import sys

from ..hub.__main__ import main as hub_main


def main() -> None:
    sys.argv = [sys.argv[0], "--source", "live", *sys.argv[1:]]
    hub_main()


if __name__ == "__main__":
    main()
