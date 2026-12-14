"""Which contract schema a gateway REST response must satisfy, by method, path and status."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from acceptance.contracts import ContractKind

HTTP_ERROR_FLOOR = 400
NO_CONTENT = 204
_UUID = r"[0-9a-fA-F-]{36}"
_ROUTES = (
    ("GET", re.compile(r"^/api/v1/candles$"), ContractKind.CANDLE_LIST),
    ("GET", re.compile(r"^/api/v1/source$"), ContractKind.MARKET_SOURCE),
    ("POST", re.compile(r"^/api/v1/source/(pause|resume)$"), ContractKind.MARKET_SOURCE),
    ("GET", re.compile(r"^/internal/v1/imported-candles$"), ContractKind.CANDLE_LIST),
    ("POST", re.compile(r"^/api/v1/session$"), ContractKind.SESSION),
    ("GET", re.compile(r"^/api/v1/session$"), ContractKind.SESSION),
    ("POST", re.compile(r"^/api/v1/runs$"), ContractKind.RUN),
    ("GET", re.compile(r"^/api/v1/runs/latest$"), ContractKind.LATEST_RUN),
    ("GET", re.compile(rf"^/api/v1/runs/{_UUID}$"), ContractKind.RUN),
    ("POST", re.compile(rf"^/api/v1/runs/{_UUID}/stop$"), ContractKind.RUN),
    ("GET", re.compile(rf"^/api/v1/runs/{_UUID}/events$"), ContractKind.EVENT_PAGE),
)


class RestRoutes:
    """The response contract of every public REST route."""

    @staticmethod
    def kind_of(method: str, url: str, status: int) -> ContractKind | None:
        """The schema a response must satisfy; None when it has no body (204)."""
        if status == NO_CONTENT:
            return None
        if status >= HTTP_ERROR_FLOOR:
            return ContractKind.PROBLEM
        path = urlparse(url).path
        for route_method, pattern, kind in _ROUTES:
            if method == route_method and pattern.match(path):
                return kind
        raise AssertionError(f"no contract is known for {method} {path} -> {status}")
