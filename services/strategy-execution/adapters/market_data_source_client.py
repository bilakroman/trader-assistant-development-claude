"""Reads `GET /api/v1/source` of `market-data` (schemas/market-source.schema.json)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from adapters.market_data_http import MarketDataHttp
from application.errors import HistoryUnavailableError

SOURCE_PATH = "/api/v1/source"
HTTP_OK = 200


class SourceMode(Enum):
    """What feeds the stream."""

    GENERATOR = "generator"
    REPLAY = "replay"


@dataclass(frozen=True)
class SourceState:
    """The parts of the answer a run needs."""

    mode: SourceMode
    cursor_time: datetime | None
    data_first_time: datetime | None


class MarketDataSourceClient:
    """Asks `market-data` which source feeds the stream and how far a replay has come."""

    def __init__(self, http: MarketDataHttp) -> None:
        """Receive the HTTP access to `market-data`."""
        self._http = http

    def read(self) -> SourceState:
        """Return the current state; any failure is `HistoryUnavailableError`."""
        answer = self._http.get(SOURCE_PATH, {})
        if answer.status != HTTP_OK:
            raise HistoryUnavailableError(f"market-data answered {answer.status} for the source state")
        try:
            document = json.loads(answer.body)
            return SourceState(
                SourceMode(document["mode"]),
                self._time(document.get("cursor_time")),
                self._time(document.get("data_first_time")),
            )
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise HistoryUnavailableError(f"market-data sent an invalid source state: {error}") from error

    @staticmethod
    def _time(value: object) -> datetime | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise TypeError(f"a timestamp must be a string, got {value!r}")
        return datetime.fromisoformat(value)
