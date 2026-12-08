"""웹 서버 (표준 라이브러리만): 작업대 화면 + REST API + 실시간 이벤트(SSE).

  GET  /                    작업대 (Hands_WRENCH/web)
  GET  /dashboard/          대시보드 (dashboard/web 파일 그대로). 아래 대시보드 API 로 이 허브의 실제 상태를 본다
  GET  /api/state · /api/stream   대시보드 상태 (dashboard/hub.py 와 같은 모양, stream 은 20 Hz)
  POST /api/options · /api/sim · /api/cal/start · /api/net/probe · /api/lab/record · /api/lab/train
       /api/lab/activate · /api/lab/delete   대시보드 버튼 (hub/dashboard_view.py 가 이 허브 기능으로 옮긴다)
  GET  /api/events          실시간 이벤트: status(1 Hz) · frame(판단 10 Hz) · sig(센서 25 Hz) · calib · train · files · toast
  GET  /api/status | /api/files | /api/config | /api/actions | /api/labels | /api/features | /api/report?name=
  POST /api/source {kind: sim|live|replay|none, seed, network, file, speed}
  POST /api/sim/action {action, dur} · /api/sim/auto {on} · /api/sim/network {name} · /api/sim/bootstrap
  POST /api/calibrate {name} · /api/record/start {name, auto_label} · /api/record/label {label, sub} · /api/record/stop
  POST /api/train {sessions[], name, preset} · /api/activate {model?, calib?, preset?}
  POST /api/config {section, key, value} · /api/config/reset · /api/display/test {state}
"""

from __future__ import annotations

import json
import mimetypes
import queue
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .core import ROOT, Hub
from .dashboard_view import ROUTES as DASH_ROUTES
from .dashboard_view import DashboardView, dumps

WEB = ROOT / "web"
DASH = ROOT.parent / "dashboard" / "web"
TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8",
         ".svg": "image/svg+xml", ".json": "application/json; charset=utf-8", ".md": "text/plain; charset=utf-8"}


def make_handler(hub: Hub):
    view = DashboardView(hub)     # 대시보드(dashboard/web)가 이 허브를 보게 하는 연결부
    routes = {
        "/api/source": lambda b: hub.set_source(b.get("kind", "none"), **{k: v for k, v in b.items() if k != "kind"}),
        "/api/sim/action": lambda b: hub.sim_action(b.get("action", ""), b.get("dur", 8.0), b.get("now", True)),
        "/api/sim/auto": lambda b: hub.sim_auto(b.get("on", True)),
        "/api/sim/network": lambda b: hub.sim_network(b.get("name", "normal")),
        "/api/sim/bootstrap": lambda b: hub.sim_bootstrap(),
        "/api/calibrate": lambda b: hub.calibrate(b.get("name", "")),
        "/api/record/start": lambda b: hub.record_start(b.get("name", ""), bool(b.get("auto_label", False))),
        "/api/record/label": lambda b: hub.record_label(b.get("label"), b.get("sub")),
        "/api/record/stop": lambda b: hub.record_stop(),
        "/api/train": lambda b: hub.train(b.get("sessions", []), b.get("name", ""), b.get("preset", ""), bool(b.get("activate", True))),
        "/api/activate": lambda b: hub.activate(model=b.get("model"), calib=b.get("calib"), preset_name=b.get("preset")),
        "/api/config": lambda b: hub.set_config(b.get("section", ""), b.get("key", ""), b.get("value")),
        "/api/config/reset": lambda b: hub.reset_config(),
        "/api/display/test": lambda b: hub.display_test(int(b.get("state", 1))),
    }

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):   # 콘솔을 조용히
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data, code: int = 200) -> None:
            self._send(code, json.dumps(data, ensure_ascii=False, default=str).encode("utf-8"), "application/json; charset=utf-8")

        def _static(self, base: Path, rel: str) -> None:
            rel = rel.lstrip("/") or "index.html"
            path = (base / rel).resolve()
            if base.resolve() not in path.parents and path != base.resolve():
                return self._send(403, b"forbidden", "text/plain")
            if path.is_dir():
                path = path / "index.html"
            if not path.exists():
                return self._send(404, f"없음: {rel}".encode("utf-8"), "text/plain; charset=utf-8")
            ctype = TYPES.get(path.suffix, mimetypes.guess_type(str(path))[0] or "application/octet-stream")
            self._send(200, path.read_bytes(), ctype)

        def do_GET(self) -> None:
            url = urlparse(self.path)
            p = url.path
            if p == "/api/events":
                return self._events()
            if p == "/api/state":
                return self._send(200, dumps(view.full_state()).encode("utf-8"), "application/json; charset=utf-8")
            if p == "/api/stream":
                return self._dash_stream()
            if p == "/api/status":
                with hub.lock:
                    return self._json(hub.status())
            if p == "/api/files":
                return self._json(hub.files())
            if p == "/api/config":
                return self._json(hub.get_config())
            if p == "/api/actions":
                from ..sim.actions import ACTIONS
                return self._json([{"key": k, "ko": a.name_ko, "wrench": a.is_wrench, "trained": a.in_training}
                                   for k, a in ACTIONS.items()])
            if p == "/api/features":
                from ..config import FEATURE_LABELS
                return self._json(FEATURE_LABELS)
            if p == "/api/labels":
                from ..config import RECORD_LABELS
                return self._json([{"key": k, "label": lab, "sub": sub, "ko": ko} for k, lab, sub, ko in RECORD_LABELS])
            if p == "/api/report":
                name = parse_qs(url.query).get("name", [""])[0]
                return self._send(200, hub.read_report(name).encode("utf-8"), "text/plain; charset=utf-8")
            if p == "/dashboard":
                self.send_response(301)
                self.send_header("Location", "/dashboard/")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            if p.startswith("/dashboard/"):
                return self._static(DASH, p[len("/dashboard/"):])
            return self._static(WEB, p)

        def do_POST(self) -> None:
            p = urlparse(self.path).path
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n) or b"{}") if n else {}
            except ValueError:
                return self._json({"ok": False, "error": "JSON 이 아닙니다"}, 400)
            if p in DASH_ROUTES:
                try:
                    out = view.post(p, body)
                except Exception as e:
                    out = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                return self._send(200, dumps(out).encode("utf-8"), "application/json; charset=utf-8")
            fn = routes.get(p)
            if fn is None:
                return self._json({"ok": False, "error": f"없는 주소 {p}"}, 404)
            try:
                return self._json(fn(body))
            except Exception as e:
                return self._json({"ok": False, "error": f"{type(e).__name__}: {e}"}, 500)

        def _events(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            q = hub.bus.subscribe()
            try:
                with hub.lock:
                    first = hub.status()
                self.wfile.write(f"event: status\ndata: {json.dumps(first, ensure_ascii=False)}\n\n".encode("utf-8"))
                self.wfile.flush()
                while True:
                    try:
                        msg = q.get(timeout=10)
                    except queue.Empty:
                        msg = ": ping\n\n"
                    self.wfile.write(msg.encode("utf-8"))
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                hub.bus.unsubscribe(q)

        def _dash_stream(self) -> None:
            """대시보드용: 상태 전체를 0.05초마다 (dashboard/hub.py 의 /api/stream 과 같은 방식)."""
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            try:
                while True:
                    self.wfile.write(f"data: {dumps(view.full_state())}\n\n".encode("utf-8"))
                    self.wfile.flush()
                    time.sleep(0.05)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass

    return Handler


def serve(hub: Hub, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer((host, port), make_handler(hub))
    srv.daemon_threads = True
    return srv
