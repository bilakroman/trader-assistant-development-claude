"""Health and metrics endpoints on a minimal standard-library HTTP server."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from application.http_metrics import HttpMetrics
from application.readiness import ReadinessCheck

LIVE_PATH = "/health/live"
READY_PATH = "/health/ready"
METRICS_PATH = "/metrics"
UNMATCHED_ROUTE = "unmatched"
METRICS_CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"
JSON_CONTENT_TYPE = "application/json"


class HealthServer:
    """Serves `/health/live` (always 200), `/health/ready` (200 or 503) and `/metrics`."""

    def __init__(
        self,
        port: int,
        readiness: ReadinessCheck,
        render_metrics: Callable[[], bytes],
        http_metrics: HttpMetrics,
        host: str = "0.0.0.0",  # noqa: S104
    ) -> None:
        """Bind the server; `port` 0 picks a free port."""
        handler = self._handler_class(readiness, render_metrics, http_metrics)
        self._server = ThreadingHTTPServer((host, port), handler)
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
    def _handler_class(
        readiness: ReadinessCheck, render_metrics: Callable[[], bytes], http_metrics: HttpMetrics
    ) -> type[BaseHTTPRequestHandler]:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802 - name prescribed by http.server
                started = time.perf_counter()
                route, status, content_type, body = self._answer()
                http_metrics.request_served("GET", route, status, time.perf_counter() - started)
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _answer(self) -> tuple[str, HTTPStatus, str, bytes]:
                if self.path == LIVE_PATH:
                    return LIVE_PATH, HTTPStatus.OK, JSON_CONTENT_TYPE, b'{"status":"live"}'
                if self.path == READY_PATH:
                    if readiness.is_ready():
                        return READY_PATH, HTTPStatus.OK, JSON_CONTENT_TYPE, b'{"status":"ready"}'
                    return (
                        READY_PATH,
                        HTTPStatus.SERVICE_UNAVAILABLE,
                        JSON_CONTENT_TYPE,
                        b'{"status":"not-ready"}',
                    )
                if self.path == METRICS_PATH:
                    return METRICS_PATH, HTTPStatus.OK, METRICS_CONTENT_TYPE, render_metrics()
                return UNMATCHED_ROUTE, HTTPStatus.NOT_FOUND, JSON_CONTENT_TYPE, b'{"status":"not-found"}'

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

        return Handler
