"""Health endpoints on a minimal standard-library HTTP server."""

from __future__ import annotations

import threading
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LIVE_PATH = "/health/live"
READY_PATH = "/health/ready"


class HealthServer:
    """Serves `/health/live` (always 200) and `/health/ready` (200 or 503)."""

    def __init__(self, port: int, is_ready: Callable[[], bool], host: str = "0.0.0.0") -> None:  # noqa: S104
        """Bind the server; `port` 0 picks a free port."""
        self._server = ThreadingHTTPServer((host, port), self._handler_class(is_ready))
        self._thread = threading.Thread(target=self._server.serve_forever, name="health", daemon=True)

    @property
    def port(self) -> int:
        """The bound port."""
        return int(self._server.server_address[1])

    def start(self) -> None:
        """Serve in a background thread."""
        self._thread.start()

    def stop(self) -> None:
        """Stop serving and release the port."""
        self._server.shutdown()
        self._server.server_close()

    @staticmethod
    def _handler_class(is_ready: Callable[[], bool]) -> type[BaseHTTPRequestHandler]:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802 - name prescribed by http.server
                if self.path == LIVE_PATH:
                    self._reply(HTTPStatus.OK, b'{"status":"live"}')
                elif self.path == READY_PATH:
                    ready = is_ready()
                    status = HTTPStatus.OK if ready else HTTPStatus.SERVICE_UNAVAILABLE
                    self._reply(status, b'{"status":"ready"}' if ready else b'{"status":"not-ready"}')
                else:
                    self._reply(HTTPStatus.NOT_FOUND, b'{"status":"not-found"}')

            def _reply(self, status: HTTPStatus, body: bytes) -> None:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

        return Handler
