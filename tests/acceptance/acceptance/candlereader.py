"""Reads of candles, of the market source state and of the internal imported candles, always validated."""

from __future__ import annotations

from datetime import datetime, timedelta

from acceptance.jsontypes import JsonObject
from acceptance.oracle import OracleCandle, format_utc, parse_utc
from acceptance.rest import ApiResponse, GatewayApi

PAGE_LIMIT = 1000
SOURCE_PATH = "/api/v1/source"
CANDLES_PATH = "/api/v1/candles"
IMPORTED_PATH = "/internal/v1/imported-candles"
FAR_FUTURE = "2100-01-01T00:00:00Z"
FAR_PAST = "2000-01-01T00:00:00Z"
IMPORTED_LIMIT = 5000
MAX_PAGES = 20


class SourceReader:
    """GET /api/v1/source through the gateway."""

    def __init__(self, api: GatewayApi) -> None:
        """Use api (with a session)."""
        self._api = api

    def reply(self) -> ApiResponse:
        """The raw answer."""
        return self._api.call("GET", SOURCE_PATH)

    def read(self) -> JsonObject:
        """The source state; fails unless the answer is 200."""
        reply = self.reply()
        assert reply.status_code == 200, f"GET {SOURCE_PATH} answered {reply.status_code}: {reply.body}"
        return reply.body

    def cursor(self) -> datetime | None:
        """cursor_time as a time, or None before the first candle."""
        text = self.read().get("cursor_time")
        return None if text is None else parse_utc(str(text))


class CandleReader:
    """GET /api/v1/candles of one instrument."""

    def __init__(self, api: GatewayApi, instrument: str) -> None:
        """Use api (with a session)."""
        self._api = api
        self._instrument = instrument

    def reply(self, timeframe: str, **params: str) -> ApiResponse:
        """One request with the given extra parameters."""
        query = {"instrument": self._instrument, "timeframe": timeframe, **params}
        return self._api.call("GET", CANDLES_PATH, params=query)

    def latest(self, timeframe: str, limit: int = PAGE_LIMIT, to: str | None = None) -> list[JsonObject]:
        """The most recent candles of a range (one request)."""
        params = {"limit": str(limit)}
        if to is not None:
            params["to"] = to
        reply = self.reply(timeframe, **params)
        assert reply.status_code == 200, f"candles {timeframe} answered {reply.status_code}: {reply.body}"
        return reply.items

    def history(self, timeframe: str, to: str = FAR_FUTURE) -> list[JsonObject]:
        """Every candle below `to`, read backwards in pages of 1000 and returned in time order."""
        collected: list[JsonObject] = []
        upper = to
        for _ in range(MAX_PAGES):
            page = self.latest(timeframe, PAGE_LIMIT, upper)
            collected = page + collected
            if len(page) < PAGE_LIMIT:
                return collected
            upper = str(page[0]["open_time"])
        raise AssertionError(f"more than {MAX_PAGES * PAGE_LIMIT} {timeframe} candles")


class ImportedReader:
    """GET /internal/v1/imported-candles of market-data, reachable only on the backend network."""

    def __init__(self, api: GatewayApi, instrument: str) -> None:
        """Use api that points at market-data (no session)."""
        self._api = api
        self._instrument = instrument

    def reply(self, timeframe: str, **params: str) -> ApiResponse:
        """One request; the parameters override the defaults."""
        query = {"instrument": self._instrument, "timeframe": timeframe, **params}
        return self._api.call("GET", IMPORTED_PATH, params=query)

    def range(self, timeframe: str, start: datetime, end: datetime) -> list[JsonObject]:
        """Every candle of [start, end), paged by moving `from` (the oldest candles come first)."""
        collected: list[JsonObject] = []
        lower = start
        for _ in range(MAX_PAGES):
            reply = self.reply(
                timeframe,
                **{"from": format_utc(lower), "to": format_utc(end), "limit": str(IMPORTED_LIMIT)},
            )
            assert reply.status_code == 200, (
                f"imported {timeframe} answered {reply.status_code}: {reply.body}"
            )
            collected.extend(reply.items)
            if len(reply.items) < IMPORTED_LIMIT:
                return collected
            lower = parse_utc(str(reply.items[-1]["open_time"])) + timedelta(minutes=1)
        raise AssertionError("imported range does not end")


class CandleComparison:
    """Equality of served candles and the oracle's candles, with a readable first difference."""

    @staticmethod
    def difference(
        served: list[JsonObject], expected: list[OracleCandle], *, closed_only: bool = True
    ) -> str | None:
        """None when the two lists are equal, else a sentence naming the first difference."""
        got = [OracleCandle.from_json(item) for item in served]
        if closed_only:
            open_ones = [item["open_time"] for item in served if not item["is_closed"]]
            if open_ones:
                return f"candles that are not closed: {open_ones[:3]}"
        for position, (left, right) in enumerate(zip(got, expected, strict=False)):
            if left.as_tuple() != right.as_tuple():
                return f"candle {position}: served {left.as_tuple()} expected {right.as_tuple()}"
        if len(got) != len(expected):
            return f"{len(got)} candles served, {len(expected)} expected"
        return None
