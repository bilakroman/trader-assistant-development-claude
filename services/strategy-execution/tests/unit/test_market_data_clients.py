"""Unit tests of the time-range history adapters of `market-data` against a scripted loopback server."""

from __future__ import annotations

import copy
import http.server
import json
import threading
import urllib.parse
from collections import deque
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from adapters.candle_list_reader import CandleListReader
from adapters.imported_candle_range_client import ImportedCandleRangeClient
from adapters.market_data_analysis_start import MarketDataAnalysisStart
from adapters.market_data_http import MarketDataHttp
from adapters.market_data_source_client import MarketDataSourceClient, SourceMode, SourceState
from adapters.published_candle_range_client import PublishedCandleRangeClient
from adapters.source_mode_range_history import SourceModeRangeHistory
from application.candle_range_history import CandleRangeHistory
from application.clock import Clock
from application.errors import HistoryUnavailableError, TimeframeNotServedError
from domain.candle import Candle
from domain.history_request import HistoryRequest
from domain.timeframe import Timeframe
from tests.support import CONTRACTS_DIR

T0 = datetime(2026, 1, 5, 0, 0, tzinfo=UTC)
CLOSED_PAYLOAD: dict[str, Any] = json.loads(
    (CONTRACTS_DIR / "examples" / "candle-message.closed.json").read_text()
)["payload"]
NOW = datetime(2026, 12, 10, 10, 37, 25, tzinfo=UTC)


class ScriptedMarketData:
    """A loopback HTTP server that gives its scripted answers in order; records path and query of each GET."""

    def __init__(self, answers: list[tuple[int, bytes]]) -> None:
        self.requests: list[tuple[str, dict[str, str]]] = []
        requests = self.requests
        script = deque(answers)

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                parts = urllib.parse.urlsplit(self.path)
                requests.append((parts.path, dict(urllib.parse.parse_qsl(parts.query))))
                status, body = script.popleft()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:
                return

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def http(self) -> MarketDataHttp:
        return MarketDataHttp(f"http://127.0.0.1:{self._server.server_address[1]}", "run-1", 2.0)

    def __enter__(self) -> ScriptedMarketData:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(5)


def items(timeframe: Timeframe, first: int, count: int, *, last_open: bool = False) -> tuple[int, bytes]:
    payloads = []
    for index in range(first, first + count):
        payload = copy.deepcopy(CLOSED_PAYLOAD)
        payload.update(
            timeframe=timeframe.value,
            open_time=MarketDataHttp.timestamp(T0 + timeframe.duration * index),
            sequence=index + 1,
            is_closed=not (last_open and index == first + count - 1),
        )
        payloads.append(payload)
    return 200, json.dumps({"items": payloads}).encode()


def source_answer(**fields: str) -> tuple[int, bytes]:
    return 200, json.dumps(
        {"source": "histdata", "instrument": "EURUSD", "state": "running", **fields}
    ).encode()


def test_the_timestamp_of_a_query_is_the_contract_utc_form() -> None:
    assert MarketDataHttp.timestamp(datetime(2026, 1, 5, 5, 4, 0, 123, tzinfo=UTC)) == "2026-01-05T05:04:00Z"


@pytest.mark.parametrize("url", ["https://market-data:8080", "market-data", "http://"])
def test_market_data_http_refuses_a_url_that_is_not_plain_http_with_a_host(url: str) -> None:
    with pytest.raises(ValueError, match="MARKET_DATA_URL"):
        MarketDataHttp(url, "run-1", 2.0)


def test_the_candle_list_reader_maps_404_to_timeframe_not_served() -> None:
    with ScriptedMarketData([(404, b"{}")]) as server:
        reader = CandleListReader(server.http())

        with pytest.raises(TimeframeNotServedError):
            reader.read("/api/v1/candles", {"instrument": "EURUSD", "timeframe": "M5"})


# --- /api/v1/candles with from/to (generator mode) ---


def test_the_published_range_is_read_from_its_end_page_by_page_and_keeps_the_closed_candles() -> None:
    request = HistoryRequest(Timeframe.M5, T0, T0 + Timeframe.M5.duration * 1500)
    answers = [items(Timeframe.M5, 500, 1000, last_open=True), items(Timeframe.M5, 0, 500)]
    with ScriptedMarketData(answers) as server:
        candles = PublishedCandleRangeClient(CandleListReader(server.http())).closed_candles(
            "EURUSD", request
        )

    assert [c.sequence for c in candles] == list(range(1, 1500))
    assert [(path, query["from"], query["to"], query["limit"]) for path, query in server.requests] == [
        ("/api/v1/candles", "2026-01-05T00:00:00Z", "2026-01-10T05:00:00Z", "1000"),
        ("/api/v1/candles", "2026-01-05T00:00:00Z", "2026-01-06T17:40:00Z", "1000"),
    ]


def test_a_published_range_that_ends_exactly_with_a_full_page_at_its_start_is_not_asked_again() -> None:
    request = HistoryRequest(Timeframe.H1, T0, T0 + timedelta(hours=1000))
    with ScriptedMarketData([items(Timeframe.H1, 0, 1000)]) as server:
        candles = PublishedCandleRangeClient(CandleListReader(server.http())).closed_candles(
            "EURUSD", request
        )

    assert len(candles) == 1000
    assert len(server.requests) == 1


# --- /internal/v1/imported-candles (replay mode, MS-37) ---


def test_the_imported_range_is_read_from_its_start_in_pages_of_5000() -> None:
    request = HistoryRequest(Timeframe.M1, T0, T0 + timedelta(minutes=7000))
    with ScriptedMarketData([items(Timeframe.M1, 0, 5000), items(Timeframe.M1, 5000, 2000)]) as server:
        candles = ImportedCandleRangeClient(CandleListReader(server.http())).closed_candles("EURUSD", request)

    assert [c.sequence for c in candles] == list(range(1, 7001))
    assert [(path, query["from"], query["to"], query["limit"]) for path, query in server.requests] == [
        ("/internal/v1/imported-candles", "2026-01-05T00:00:00Z", "2026-01-09T20:40:00Z", "5000"),
        ("/internal/v1/imported-candles", "2026-01-08T11:20:00Z", "2026-01-09T20:40:00Z", "5000"),
    ]
    assert server.requests[0][1]["instrument"] == "EURUSD"
    assert server.requests[0][1]["timeframe"] == "M1"


def test_an_imported_range_filled_by_one_full_page_stops_at_its_end() -> None:
    request = HistoryRequest(Timeframe.M1, T0, T0 + timedelta(minutes=5000))
    with ScriptedMarketData([items(Timeframe.M1, 0, 5000)]) as server:
        candles = ImportedCandleRangeClient(CandleListReader(server.http())).closed_candles("EURUSD", request)

    assert len(candles) == 5000
    assert len(server.requests) == 1


def test_imported_candles_of_an_instrument_that_was_not_imported_are_not_served() -> None:
    request = HistoryRequest(Timeframe.H1, T0, T0 + timedelta(days=1))
    with ScriptedMarketData([(404, b'{"code": "NOT_FOUND"}')]) as server:
        client = ImportedCandleRangeClient(CandleListReader(server.http()))

        with pytest.raises(TimeframeNotServedError):
            client.closed_candles("EURUSD", request)


# --- /api/v1/source ---


def test_the_source_client_reads_the_mode_and_the_replay_times() -> None:
    answer = source_answer(
        mode="replay", cursor_time="2026-01-05T05:04:00Z", data_first_time="2025-01-02T00:00:00Z"
    )
    with ScriptedMarketData([answer]) as server:
        state = MarketDataSourceClient(server.http()).read()

    assert state == SourceState(
        SourceMode.REPLAY, datetime(2026, 1, 5, 5, 4, tzinfo=UTC), datetime(2025, 1, 2, tzinfo=UTC)
    )
    assert server.requests == [("/api/v1/source", {})]


def test_the_source_client_reads_a_generator_without_times() -> None:
    with ScriptedMarketData([source_answer(mode="generator")]) as server:
        assert MarketDataSourceClient(server.http()).read() == SourceState(SourceMode.GENERATOR, None, None)


@pytest.mark.parametrize(
    "answer",
    [
        (500, b"{}"),
        (200, b"not json"),
        (200, b"{}"),
        (200, b'{"mode": "tape"}'),
        (200, b'{"mode": "replay", "cursor_time": 5}'),
    ],
)
def test_the_source_client_reports_every_failure_as_history_unavailable(answer: tuple[int, bytes]) -> None:
    with ScriptedMarketData([answer]) as server:
        client = MarketDataSourceClient(server.http())

        with pytest.raises(HistoryUnavailableError):
            client.read()


# --- the choice of the endpoint and the start moment ---


class RecordingRange(CandleRangeHistory):
    def __init__(self) -> None:
        self.requests: list[HistoryRequest] = []

    def closed_candles(self, instrument: str, request: HistoryRequest) -> list[Candle]:
        self.requests.append(request)
        return []


class FixedClock(Clock):
    def now(self) -> datetime:
        return NOW


@pytest.mark.parametrize(("mode", "replay_asked"), [("replay", 2), ("generator", 0)])
def test_the_range_comes_from_the_endpoint_of_the_mode_which_is_read_once(
    mode: str, replay_asked: int
) -> None:
    replay, published = RecordingRange(), RecordingRange()
    request = HistoryRequest(Timeframe.H1, T0, T0 + timedelta(days=1))
    with ScriptedMarketData([source_answer(mode=mode)]) as server:
        history = SourceModeRangeHistory(MarketDataSourceClient(server.http()), replay, published)
        history.closed_candles("EURUSD", request)
        history.closed_candles("EURUSD", request)

    assert (len(replay.requests), len(published.requests)) == (replay_asked, 2 - replay_asked)
    assert len(server.requests) == 1


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (
            source_answer(mode="replay", cursor_time="2026-01-05T05:04:00Z"),
            datetime(2026, 1, 5, 5, 5, tzinfo=UTC),
        ),
        (
            source_answer(mode="replay", data_first_time="2025-01-02T00:00:00Z"),
            datetime(2025, 1, 2, tzinfo=UTC),
        ),
        (source_answer(mode="generator"), NOW),
    ],
)
def test_the_start_moment_is_the_end_of_the_replay_cursor_minute_or_the_clock(
    answer: tuple[int, bytes], expected: datetime
) -> None:
    with ScriptedMarketData([answer]) as server:
        start = MarketDataAnalysisStart(MarketDataSourceClient(server.http()), FixedClock())

        assert start.moment() == expected


def test_a_replay_without_imported_data_has_no_start_moment() -> None:
    with ScriptedMarketData([source_answer(mode="replay")]) as server:
        start = MarketDataAnalysisStart(MarketDataSourceClient(server.http()), FixedClock())

        with pytest.raises(HistoryUnavailableError, match="no imported data"):
            start.moment()
