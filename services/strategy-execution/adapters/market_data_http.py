"""Plain HTTP GET to the internal API of `market-data`."""

from __future__ import annotations

import http.client
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from application.errors import HistoryUnavailableError

CORRELATION_HEADER = "X-Correlation-Id"


@dataclass(frozen=True)
class HttpAnswer:
    """Status and body of one answer."""

    status: int
    body: bytes


class MarketDataHttp:
    """Sends GET requests with the run's correlation id; a transport failure is `HistoryUnavailableError`."""

    def __init__(self, base_url: str, correlation_id: str, timeout_s: float) -> None:
        """Receive the internal URL of `market-data`, the id sent with each request and the timeout."""
        parts = urllib.parse.urlsplit(base_url)
        if parts.scheme != "http" or not parts.hostname:
            raise ValueError(f"MARKET_DATA_URL must be an http URL with a host, got {base_url!r}")
        self._host = parts.hostname
        self._port = parts.port or 80
        self._correlation_id = correlation_id
        self._timeout_s = timeout_s

    def get(self, path: str, query: Mapping[str, str | int]) -> HttpAnswer:
        """Send `GET path?query` and return the answer."""
        target = f"{path}?{urllib.parse.urlencode(query)}" if query else path
        connection = http.client.HTTPConnection(self._host, self._port, timeout=self._timeout_s)
        try:
            connection.request("GET", target, headers={CORRELATION_HEADER: self._correlation_id})
            response = connection.getresponse()
            return HttpAnswer(response.status, response.read())
        except (OSError, http.client.HTTPException) as error:
            raise HistoryUnavailableError(f"market-data is not reachable: {error}") from error
        finally:
            connection.close()

    @staticmethod
    def timestamp(value: datetime) -> str:
        """Format an instant as the contract's UTC timestamp (`2026-01-05T05:00:00Z`)."""
        return value.astimezone(UTC).replace(tzinfo=None).isoformat(timespec="seconds") + "Z"
