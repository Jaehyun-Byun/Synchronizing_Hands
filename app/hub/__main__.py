"""허브 실행: uv run python -m app.hub [--source live|sim|none (기본 live)] [--seed 1] [--port 8765] [--open] [--data 폴더] [--no-udp]

대시보드 http://127.0.0.1:8765/  (실시간 모니터, 모델 학습소, 손동작 재현)
UDP 6002, 6100, 6101 은 이 허브 하나만 연다. 허브를 두 번 켜면 나중 것이 '포트 사용 중'으로 실패한다.
"""

from __future__ import annotations

import argparse
import webbrowser
from pathlib import Path

from .core import DATA, Hub
from .server import serve


def main() -> None:
    ap = argparse.ArgumentParser(description="Synchronizing Hands 허브 (웹 대시보드)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--source", default="live", choices=("sim", "live", "none"), help="기본 live: ESP32 암밴드를 켜면 바로 받는다")
    ap.add_argument("--seed", type=int, default=1, help="시뮬 사람 번호")
    ap.add_argument("--open", action="store_true", help="브라우저 열기")
    ap.add_argument("--data", default=None, help="데이터 폴더 (기본: app/data)")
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
    print(f"허브 실행 중 → 대시보드 {url}   종료: Ctrl+C")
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
