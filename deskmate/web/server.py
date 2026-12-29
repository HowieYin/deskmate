"""Zero-dependency HTTP server for the single-board 松果 CAM DeskMate simulator."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from typing import Any

from deskmate.core.state_machine import DeskMateEngine
from deskmate.hal.base import FrameSampleEvent


INDEX_HTML_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")


class DeskMateWebServer:
    """Wraps ThreadingHTTPServer with API routes bound to a DeskMateEngine."""

    def __init__(self, engine: DeskMateEngine, host: str = "127.0.0.1", port: int = 8765) -> None:
        self.engine = engine
        self.host = host
        self.port = port

        handler_cls = self._make_handler(engine)
        self.httpd = ThreadingHTTPServer((host, port), handler_cls)
        self.server_address = self.httpd.server_address

    @property
    def actual_port(self) -> int:
        return int(self.server_address[1])

    def serve_forever(self) -> None:
        self.httpd.serve_forever()

    def shutdown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()

    @staticmethod
    def _make_handler(engine: DeskMateEngine) -> type[BaseHTTPRequestHandler]:
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send_json(self, status: int, data: dict[str, Any]) -> None:
                body = json.dumps(data, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _read_json(self) -> dict[str, Any]:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0:
                    return {}
                raw = self.rfile.read(length).decode("utf-8")
                return json.loads(raw) if raw else {}

            def do_GET(self) -> None:  # noqa: N802
                path = self.path.split("?", 1)[0]
                if path in ("/", "/index.html"):
                    try:
                        with open(INDEX_HTML_PATH, "rb") as f:
                            body = f.read()
                        self.send_response(200)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                    except OSError:
                        self._send_json(500, {"error": "index.html missing"})
                    return

                if path == "/api/state":
                    self._send_json(200, engine.get_full_state())
                    return

                if path == "/api/probe":
                    res = engine.probe_api()
                    self._send_json(200, {"probe": res, "state": engine.get_full_state()})
                    return

                self._send_json(404, {"error": "Not found"})

            def do_POST(self) -> None:  # noqa: N802
                path = self.path.split("?", 1)[0]
                try:
                    body = self._read_json()
                except json.JSONDecodeError:
                    self._send_json(400, {"error": "Invalid JSON"})
                    return

                if path == "/api/trigger/frame":
                    event = FrameSampleEvent(
                        scene_hint=str(body.get("scene_hint", "open_camera")),
                        image_b64=body.get("image_b64"),
                        meta=body.get("meta") if isinstance(body.get("meta"), dict) else {},
                    )
                    res = engine.handle_frame_sample(event)
                    self._send_json(200, {"result": res, "state": engine.get_full_state()})
                    return

                if path == "/api/trigger/touch":
                    action = str(body.get("action", ""))
                    res = engine.handle_touch_action(action, body)
                    self._send_json(200, {"result": res, "state": engine.get_full_state()})
                    return

                self._send_json(404, {"error": "Not found"})

        return Handler
