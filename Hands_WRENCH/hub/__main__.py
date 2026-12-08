"""허브 실행: uv run python -m Hands_WRENCH.hub [--source sim|live|none] [--seed 1] [--port 8765] [--open] [--data 폴더] [--no-udp]

작업대  http://127.0.0.1:8765/            (보정·녹화·학습·설정·시뮬 검증)
대시보드 http://127.0.0.1:8765/dashboard/  (센서 지도·판단 과정·3D 손: 같은 허브의 같은 데이터)
UDP 6002·6100·6101 은 이 허브 하나만 연다. dashboard/hub.py 를 같이 켜면 둘 중 하나가 '포트 사용 중'으로 실패한다.
"""

from __future__ import annotations

import argparse
import webbrowser
from pathlib import Path

from .core import DATA, Hub
from .server import serve


def main() -> None:
    ap = argparse.ArgumentParser(description="Hands_WRENCH 허브 (웹 작업대)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--source", default="sim", choices=("sim", "live", "none"))
    ap.add_argument("--seed", type=int, default=1, help="시뮬 사람 번호")
    ap.add_argument("--open", action="store_true", help="브라우저 열기")
    ap.add_argument("--data", default=None, help="데이터 폴더 (기본: Hands_WRENCH/data)")
    ap.add_argument("--no-udp", action="store_true", help="UDP 6002·6100·6101 을 열지 않는다 (다른 허브가 켜져 있을 때 시험용)")
    ap.add_argument("--trigger", default="wrench", choices=("wrench", "index"),
                    help="보조자 출력 기준: wrench(기본 렌치 인식) | index(검지 압력 누름 직결)")
    args = ap.parse_args()

    hub = Hub(Path(args.data) if args.data else DATA, udp=not args.no_udp, trigger_mode=args.trigger)
    if args.source != "none":
        r = hub.set_source(args.source, seed=args.seed)
        if not r.get("ok"):
            print("입력 시작 실패:", r.get("error"))
    srv = serve(hub, port=args.port)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Hands_WRENCH 허브 실행 중 → 작업대 {url}  ·  대시보드 {url}dashboard/   종료: Ctrl+C")
    if hub.display.error:
        print("  보조자 화면 연결 불가:", hub.display.error)
    if args.open:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        hub.stop_source()
        srv.server_close()


if __name__ == "__main__":
    main()
