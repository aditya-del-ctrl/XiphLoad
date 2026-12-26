"""Localhost HTTP bridge for browser extension integration."""

from __future__ import annotations

import json
import os
import threading
from pathlib import PureWindowsPath
from urllib.parse import urlsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

BRIDGE_HOST = "127.0.0.1"
BRIDGE_PORT = 47391
_port = os.getenv("XIPHLOAD_BRIDGE_PORT", "")
if _port.isascii() and _port.isdigit() and len(_port) <= 5 and 1024 <= int(_port) <= 65535:
    BRIDGE_PORT = int(_port)


class ExtensionBridgeServer:
    """Lightweight localhost HTTP server receiving download requests from browser extensions."""

    def __init__(
        self,
        on_download_request: Callable[[str, str], None],
        on_show_request: Callable[[], None] | None = None,
    ) -> None:
        self.on_download_request = on_download_request
        self.on_show_request = on_show_request
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        callback = self.on_download_request
        show_callback = self.on_show_request

        class BridgeHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def _send_json(self, code: int, payload: dict) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                origin = self.headers.get("Origin", "")
                if origin.startswith("chrome-extension://"):
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                    self.send_header("Access-Control-Allow-Headers", "Content-Type")
                    self.send_header("Access-Control-Allow-Private-Network", "true")
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self):
                self._send_json(200, {"ok": True})

            def do_GET(self):
                if self.path == "/ping":
                    self._send_json(200, {"status": "ok", "app": "XiphLoad"})
                else:
                    self._send_json(404, {"error": "Not found"})

            def do_POST(self):
                origin = self.headers.get("Origin")
                if origin and not origin.startswith("chrome-extension://"):
                    self._send_json(403, {"error": "Origin not allowed"})
                    return
                if self.path == "/show":
                    if show_callback:
                        show_callback()
                    self._send_json(200, {"status": "shown"})
                    return
                if self.path != "/download":
                    self._send_json(404, {"error": "Not found"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if self.headers.get_content_type() != "application/json":
                        self._send_json(415, {"error": "Expected JSON"})
                        return
                    if not 0 < length <= 65536:
                        self._send_json(413, {"error": "Invalid request size"})
                        # Windows may reset the response if unread input is still buffered.
                        if length > 65536:
                            self.connection.settimeout(0.25)
                            try:
                                self.rfile.read(min(length, 131072))
                            except OSError:
                                pass
                        return
                    self.connection.settimeout(5)
                    raw = self.rfile.read(length).decode("utf-8")
                    data = json.loads(raw) if raw else {}
                    if not isinstance(data, dict) or not isinstance(data.get("url"), str):
                        raise ValueError
                    url = data["url"].strip()
                    parsed = urlsplit(url)
                    if parsed.scheme not in ("http", "https") or not parsed.hostname or any(c.isspace() for c in url):
                        raise ValueError
                    filename = PureWindowsPath(str(data.get("filename") or "")).name
                except (ValueError, OSError):
                    self._send_json(400, {"error": "Invalid download request"})
                    return
                try:
                    callback(url, filename)
                    self._send_json(200, {"status": "accepted", "url": url})
                except Exception as exc:
                    self._send_json(500, {"error": str(exc)})

        try:
            self._server = ThreadingHTTPServer((BRIDGE_HOST, BRIDGE_PORT), BridgeHandler)
        except OSError:
            return False

        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="ExtensionBridge",
            daemon=True,
        )
        self._thread.start()
        return True

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
