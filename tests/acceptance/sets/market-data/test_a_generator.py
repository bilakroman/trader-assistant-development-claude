"""Checks of the market-data set in generator mode (market-data with the stack defaults and T of set.env):
NC-I1-01, NC-I3-05 (generator), AC-I1-04 (candle stream part), AC-I1-06, AC-I1-11 (service part) and
AC-I4-09 (a), M3 in generator mode (iteration 4; written from acceptance-i4.md and streams.md rule 6).

Old tests (iteration 3 suite): checks/test_api.py::test_AC_I1_06, test_AC_I1_11 and
checks/test_i3_import.py::test_NC_I3_05_generator read the gateway through web; here the same conditions are
read from market-data itself (REST) and from market.candles.v1. NC-I1-01 and AC-I1-04 had no test of their own
in the iteration 3 suite; their conditions are those of docs/acceptance.md of iteration 1.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import timedelta

import pytest

from acceptance.candlereader import CandleComparison, CandleReader, ImportedReader
from acceptance.config import DeployDefaults
from acceptance.contracts import ContractKind, ContractValidator
from acceptance.history import HistoryQuery
from acceptance.jsontypes import JsonObject
from acceptance.kafka import ParsedMessage, TopicTap, ValidatedView
from acceptance.marketset import MarketDataHost
from acceptance.oracle import M3, OracleCandle, StreamOracle, format_utc, parse_utc
from acceptance.rest import CANDLES_PATH, GatewayApi
from acceptance.setconfig import SetSettings

CANDLES_TOPIC = "market.candles.v1"
PROBLEM_MEDIA_TYPE = "application/problem+json"
PRICE_FIELDS = ("open_time", "open", "high", "low", "close")
HISTORY_CANDLES = 300
# AC-I1-04: 22 x T of the stream; four events of every-fifth-candle need 20 closed candles, 5 minutes apart.
STREAM_WINDOW_T = 22
CLOSED_CANDLES_NEEDED = 20
ONE_MINUTE = timedelta(minutes=1)
# AC-I1-11
RESTART_SETTINGS = {
    "GENERATOR_CANDLE_INTERVAL_MS": "1000",
    "GENERATOR_SEED": "7",
    "GENERATOR_HISTORY_CANDLES": "100",
}
RESTART_CANDLE_INTERVAL_S = 1.0
RESTART_HISTORY_CANDLES = 100
PACE_CANDLES = 10
PACE_TOLERANCE = 0.2
PACE_FACTOR_LIMIT = 0.6
PACE_TIMEOUT_INTERVALS = 20
MS_PER_S = 1000.0
FRAME_WAIT_S = 0.2
# AC-I4-09 (a): the history of an empty store is GENERATOR_HISTORY_CANDLES M1 candles from
# GENERATOR_START_TIME; the live stream is watched for M3_WINDOW_T x T (four M3 candles take 12 x T).
M3_MINUTES = 3
M3_STEP = timedelta(minutes=M3_MINUTES)
M3_WINDOW_T = 20
M3_LIVE_CANDLES_NEEDED = 3
UPDATED_TYPE = "candle.updated"
CLOSED_TYPE = "candle.closed"


class StreamWindow:
    """The validated messages of market.candles.v1 during a period of time."""

    def __init__(self, set_settings: SetSettings, validator: ContractValidator) -> None:
        """Observe the topic of the set's Kafka; every message is validated."""
        self._tap = TopicTap(set_settings.kafka_bootstrap, CANDLES_TOPIC, from_beginning=False)
        self._view = ValidatedView(self._tap, ContractKind.CANDLE_MESSAGE, validator)

    def __enter__(self) -> StreamWindow:
        """Start observing."""
        self._tap.start()
        return self

    def __exit__(self, *_: object) -> None:
        """Stop observing."""
        self._tap.stop()

    def messages(self) -> list[ParsedMessage]:
        """Everything observed so far, validated."""
        return self._view.refresh()

    def first_m1_arrivals(self) -> dict[str, float]:
        """open_time -> arrival of the first version of each M1 candle."""
        first: dict[str, float] = {}
        for message in self.messages():
            if message.payload["timeframe"] == "M1":
                first.setdefault(str(message.payload["open_time"]), message.record.received_at)
        return first


@pytest.fixture(scope="module")
def history(deploy_defaults: DeployDefaults) -> HistoryQuery:
    """The first candles of the synthetic history (seed and start time of the stack defaults)."""
    return HistoryQuery(deploy_defaults)


@pytest.fixture(scope="module")
def seed_42_history(market_api: GatewayApi, history: HistoryQuery) -> list[JsonObject]:
    """The first 300 candles of the history the set started with (seed 42)."""
    reply = market_api.call("GET", CANDLES_PATH, params=history.first_candles(HISTORY_CANDLES))
    assert reply.status_code == 200, f"{reply.status_code} {reply.body}"
    return reply.items


class CandlePrices:
    """The fields of a candle that AC-I1-06 and AC-I1-11 compare."""

    @staticmethod
    def of(items: list[JsonObject]) -> list[tuple[str, ...]]:
        """open_time and the four prices of each candle."""
        return [tuple(str(item[field]) for field in PRICE_FIELDS) for item in items]


@pytest.mark.kind("behaviour")
def test_NC_I1_01_candles_without_instrument(market_api: GatewayApi) -> None:
    """GET /api/v1/candles without instrument: 400, application/problem+json, code VALIDATION_FAILED."""
    reply = market_api.call("GET", CANDLES_PATH, params={"timeframe": "M1"})
    assert reply.status_code == 400, f"{reply.status_code} {reply.body}"
    assert reply.content_type.startswith(PROBLEM_MEDIA_TYPE), reply.content_type
    assert reply.body.get("code") == "VALIDATION_FAILED", reply.body


@pytest.mark.kind("behaviour")
def test_NC_I3_05_internal_endpoint_absent_in_generator_mode(internal: ImportedReader) -> None:
    """The internal endpoint does not exist in generator mode: 404 NOT_FOUND."""
    reply = internal.reply("M1", **{"from": "2026-01-05T00:00:00Z", "to": "2026-01-06T00:00:00Z"})
    assert (reply.status_code, reply.body.get("code")) == (404, "NOT_FOUND"), (
        f"{reply.status_code} {reply.body}"
    )


@pytest.mark.kind("behaviour")
def test_AC_I1_04_candle_stream_part(set_settings: SetSettings, validator: ContractValidator) -> None:
    """For 22 x T the stream closes M1 candles: at least 20, one minute apart, each once."""
    with StreamWindow(set_settings, validator) as window:
        time.sleep(STREAM_WINDOW_T * set_settings.candle_interval_s)
        messages = window.messages()
    closed = [m for m in messages if m.payload["timeframe"] == "M1" and m.payload["is_closed"]]
    assert all(m.body["type"] == "candle.closed" for m in closed), "a closed M1 candle is not candle.closed"
    times = [parse_utc(str(m.payload["open_time"])) for m in closed]
    assert len(times) >= CLOSED_CANDLES_NEEDED, (
        f"{len(times)} closed M1 candles in {STREAM_WINDOW_T} x T, at least {CLOSED_CANDLES_NEEDED} needed"
    )
    steps = {later - earlier for earlier, later in zip(times, times[1:], strict=False)}
    assert steps == {ONE_MINUTE}, f"closed M1 candles are not one minute apart: {sorted(steps)}"


@pytest.mark.kind("behaviour")
def test_AC_I1_06_same_history_after_restart(
    market_api: GatewayApi,
    market_host: MarketDataHost,
    history: HistoryQuery,
    seed_42_history: list[JsonObject],
) -> None:
    """After the set's stack is stopped and started (volumes kept) the first 300 candles are identical."""
    market_host.stack_restart()
    after = market_api.call("GET", CANDLES_PATH, params=history.first_candles(HISTORY_CANDLES)).items
    assert len(seed_42_history) == len(after) == HISTORY_CANDLES, (len(seed_42_history), len(after))
    differing = [
        i
        for i, (a, b) in enumerate(zip(CandlePrices.of(seed_42_history), CandlePrices.of(after), strict=True))
        if a != b
    ]
    assert not differing, f"candles differ at positions {differing[:10]}"


@pytest.fixture
def other_generator_settings(market_host: MarketDataHost) -> Iterator[None]:
    """AC-I1-11 needs an empty database; afterwards the set's defaults on an empty database again."""
    market_host.stack_clean_start(RESTART_SETTINGS)
    yield
    market_host.stack_clean_start({})


@pytest.mark.kind("behaviour")
@pytest.mark.usefixtures("other_generator_settings")
def test_AC_I1_11_other_generator_settings(
    set_settings: SetSettings,
    validator: ContractValidator,
    market_api: GatewayApi,
    deploy_defaults: DeployDefaults,
    history: HistoryQuery,
    seed_42_history: list[JsonObject],
) -> None:
    """Interval 1000 ms, seed 7, 100 history candles: double pace, other history, 100 candles served."""
    baseline_s = int(deploy_defaults.value("GENERATOR_CANDLE_INTERVAL_MS")) / MS_PER_S
    with StreamWindow(set_settings, validator) as window:
        deadline = time.monotonic() + PACE_TIMEOUT_INTERVALS * RESTART_CANDLE_INTERVAL_S
        while len(window.first_m1_arrivals()) < PACE_CANDLES and time.monotonic() < deadline:
            time.sleep(FRAME_WAIT_S)
        first_seen = window.first_m1_arrivals()
    assert len(first_seen) >= PACE_CANDLES, f"only {len(first_seen)} candles within the timeout"
    arrivals = sorted(first_seen.values())[1:]  # the first candle is joined in the middle of its interval
    pace_s = (arrivals[-1] - arrivals[0]) / (len(arrivals) - 1)
    assert abs(pace_s - RESTART_CANDLE_INTERVAL_S) <= PACE_TOLERANCE * RESTART_CANDLE_INTERVAL_S, (
        f"a candle every {pace_s:.2f} s, expected {RESTART_CANDLE_INTERVAL_S} s"
    )
    assert pace_s <= PACE_FACTOR_LIMIT * baseline_s, (
        f"pace {pace_s:.2f} s is not twice as fast as {baseline_s} s"
    )
    now = market_api.call("GET", CANDLES_PATH, params=history.first_candles(RESTART_HISTORY_CANDLES)).items
    assert len(now) == RESTART_HISTORY_CANDLES, f"{len(now)} history candles"
    identical = sum(
        a == b
        for a, b in zip(
            CandlePrices.of(now), CandlePrices.of(seed_42_history[:RESTART_HISTORY_CANDLES]), strict=True
        )
    )
    assert identical < RESTART_HISTORY_CANDLES, "the history is identical to the one of seed 42"


@pytest.mark.kind("behaviour")
def test_AC_I4_09_a_m3_in_generator_mode(
    set_settings: SetSettings,
    validator: ContractValidator,
    market_api: GatewayApi,
    deploy_defaults: DeployDefaults,
    history: HistoryQuery,
) -> None:
    """Generator mode, empty store: one M3 history candle per three M1 candles (6000), contiguous, each the
    aggregate of its three M1 candles; live M3 candles go through candle.updated, then one candle.closed."""
    history_candles = int(deploy_defaults.value("GENERATOR_HISTORY_CANDLES"))
    start = parse_utc(deploy_defaults.value("GENERATOR_START_TIME"))
    end = format_utc(start + timedelta(minutes=history_candles))
    reader = CandleReader(market_api, history.instrument)
    m1 = reader.history("M1", end)
    assert len(m1) == history_candles, f"{len(m1)} M1 history candles, {history_candles} expected"
    m3 = reader.history(M3, end)
    assert len(m3) == history_candles // M3_MINUTES, (
        f"{len(m3)} M3 history candles, {history_candles // M3_MINUTES} expected"
    )
    times = [parse_utc(str(item["open_time"])) for item in m3]
    assert times[0] == start, f"the first M3 candle opens at {times[0]}, the history at {start}"
    holes = [earlier for earlier, later in zip(times, times[1:], strict=False) if later - earlier != M3_STEP]
    assert not holes, f"the M3 history is not contiguous after {[format_utc(t) for t in holes[:5]]}"
    expected = StreamOracle([OracleCandle.from_json(item) for item in m1], (M3,)).closed(M3)
    difference = CandleComparison.difference(m3, expected)
    assert difference is None, f"M3 history against the aggregates of its M1 candles: {difference}"
    with StreamWindow(set_settings, validator) as window:
        time.sleep(M3_WINDOW_T * set_settings.candle_interval_s)
        messages = window.messages()
    LiveM3.assert_versions(messages)


class LiveM3:
    """The M3 candles of the live stream that were watched from their first minute to their close."""

    @staticmethod
    def assert_versions(messages: list[ParsedMessage]) -> None:
        """Each such candle: candle.updated versions, then one candle.closed equal to its M1 candles."""
        m3 = [m for m in messages if m.payload["timeframe"] == M3]
        first_m1 = min(
            (parse_utc(str(m.payload["open_time"])) for m in messages if m.payload["timeframe"] == "M1"),
            default=None,
        )
        assert first_m1 is not None and m3, "no M1 or no M3 message in the window"
        closed_m1 = [
            OracleCandle.from_json(m.payload)
            for m in messages
            if m.payload["timeframe"] == "M1" and m.payload["is_closed"]
        ]
        watched = sorted(
            {
                str(m.payload["open_time"])
                for m in m3
                if m.payload["is_closed"] and parse_utc(str(m.payload["open_time"])) > first_m1
            }
        )
        assert len(watched) >= M3_LIVE_CANDLES_NEEDED, (
            f"{len(watched)} M3 candles watched from start to close, {M3_LIVE_CANDLES_NEEDED} needed"
        )
        for opened in watched:
            versions = [m for m in m3 if m.payload["open_time"] == opened]
            kinds = [str(m.body["type"]) for m in versions]
            assert kinds.count(CLOSED_TYPE) == 1 and kinds[-1] == CLOSED_TYPE, f"M3 {opened}: {kinds}"
            assert kinds[:-1] and set(kinds[:-1]) == {UPDATED_TYPE}, f"M3 {opened}: {kinds}"
            assert [bool(m.payload["is_closed"]) for m in versions[:-1]] == [False] * (len(versions) - 1)
            start = parse_utc(opened)
            minutes = [c for c in closed_m1 if start <= c.open_time < start + M3_STEP]
            expected = StreamOracle(minutes, (M3,)).closed(M3)
            got = OracleCandle.from_json(versions[-1].payload)
            assert len(minutes) == M3_MINUTES and [got.as_tuple()] == [c.as_tuple() for c in expected], (
                f"M3 {opened}: closed {got.as_tuple()}, aggregate of its M1 candles "
                f"{[c.as_tuple() for c in expected]}"
            )
