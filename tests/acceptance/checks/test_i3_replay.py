"""Replay checks of iteration 3 on one watched replay: AC-I3-04, 05, 06, 07."""

from __future__ import annotations

import statistics
from collections.abc import Iterator
from datetime import datetime, timedelta

import httpx
import pytest

from acceptance.account import ThrowawayAccount
from acceptance.bridge import HostBridge
from acceptance.candlereader import (
    IMPORTED_PATH,
    CandleComparison,
    CandleReader,
    ImportedReader,
    SourceReader,
)
from acceptance.config import Settings
from acceptance.contracts import ContractValidator
from acceptance.hostfacts import HostFacts
from acceptance.jsontypes import JsonObject
from acceptance.oracle import (
    AGGREGATED,
    MINUTES,
    CsvFixture,
    OracleCandle,
    StreamOracle,
    format_utc,
    parse_utc,
)
from acceptance.portplan import PortPlan
from acceptance.replaywatch import ReplayRecording, ReplayWatcher, Snapshot
from acceptance.rest import GatewayApi
from acceptance.stackconfig import StackConfig
from acceptance.stackfacts import StackInspection

RATE_TOLERANCE = 0.2
RATE_WINDOW_S = 2.0
RATE_WINDOW_START_S = 1.0
UNKNOWN_INSTRUMENT = "USDJPY"
TIMEFRAME_RANK = {"M5": 0, "M15": 1, "H1": 2}
ALL_TIMEFRAMES = ("M1", *AGGREGATED)


@pytest.fixture(scope="module")
def recording(
    settings: Settings, validator: ContractValidator, eurusd: CsvFixture, account: ThrowawayAccount
) -> Iterator[ReplayRecording]:
    """One replay, watched from its first message to the end of the data."""
    config = StackConfig.read(settings.stack_env_file)
    api = GatewayApi(settings.web_url, validator, "rest:web")
    assert api.login(account).status_code == 200
    watcher = ReplayWatcher(
        HostBridge(settings.run_dir / "bridge"),
        validator,
        settings.kafka_bootstrap,
        SourceReader(api),
        CandleReader(api, config.instrument),
        len(eurusd.rows),
    )
    yield watcher.watch()


def _row_tuple(candle: OracleCandle) -> tuple[str, str, str, str, str]:
    return candle.as_tuple()


def _m1_messages(recording: ReplayRecording) -> list[JsonObject]:
    return [m.payload for m in recording.messages if m.payload["timeframe"] == "M1"]


def test_AC_I3_04(recording: ReplayRecording, eurusd: CsvFixture, stack_config: StackConfig) -> None:
    """Source state, first candle, histdata candles without volume, served = published, rate."""
    first = recording.first_source
    assert (first["mode"], first["source"], first["instrument"]) == (
        "replay",
        "histdata",
        stack_config.instrument,
    )
    assert first["data_first_time"] == format_utc(eurusd.first_time), first
    assert first["data_last_time"] == format_utc(eurusd.last_time), first
    m1 = _m1_messages(recording)
    assert m1, "no M1 message was published"
    assert _row_tuple(OracleCandle.from_json(m1[0])) == _row_tuple(eurusd.rows[0]), (
        f"the first candle published is {m1[0]['open_time']}, the first fixture row is {eurusd.first_time}"
    )
    assert all(
        m.body["type"] == "candle.closed" for m in recording.messages if m.payload["timeframe"] == "M1"
    )
    for message in recording.messages:
        payload = message.payload
        assert payload["source"] == "histdata" and "volume" not in payload, payload
    assert recording.snapshots, "no snapshot was taken while the replay ran"
    for snapshot in recording.snapshots:
        _served_equals_published(snapshot, eurusd)
    _rate_within_tolerance(recording, stack_config.rate)


def _served_equals_published(snapshot: Snapshot, eurusd: CsvFixture) -> None:
    served = snapshot.with_to["M1"]
    assert served, "no M1 candle served"
    last = parse_utc(str(served[-1]["open_time"]))
    assert snapshot.cursor_before <= last <= snapshot.cursor_after, (
        f"last served M1 {last} is outside the cursor interval "
        f"{snapshot.cursor_before} .. {snapshot.cursor_after}"
    )
    difference = CandleComparison.difference(served, eurusd.up_to(last))
    assert difference is None, (
        f"the M1 candles served differ from the fixture rows up to the cursor: {difference}"
    )
    for timeframe, items in snapshot.with_to.items():
        for item in items:
            assert item["source"] == "histdata" and "volume" not in item, (timeframe, item)
            assert timeframe != "M1" or item["is_closed"] is True, item


def _rate_within_tolerance(recording: ReplayRecording, rate: int) -> None:
    """The median rate of the 2 s windows of the replay is within 20 % of the configured rate.

    The median, not one window: a loaded laptop stalls single windows; the pacing is what is checked.
    """
    times = [
        arrival
        for message, arrival in zip(recording.messages, recording.arrival_times, strict=False)
        if message.payload["timeframe"] == "M1"
    ]
    first, last = times[0] + RATE_WINDOW_START_S, times[-1] - RATE_WINDOW_START_S
    rates = []
    start = first
    while start + RATE_WINDOW_S <= last:
        counted = sum(1 for arrival in times if start <= arrival < start + RATE_WINDOW_S)
        rates.append(counted / RATE_WINDOW_S)
        start += RATE_WINDOW_S
    assert rates, "the replay was shorter than one measuring window"
    measured = statistics.median(rates)
    assert abs(measured - rate) <= RATE_TOLERANCE * rate, (
        f"median {measured:.1f} candles per second over {len(rates)} windows of {RATE_WINDOW_S:.0f} s "
        f"({[round(r) for r in rates]}), configured {rate}"
    )


def test_AC_I3_05(
    recording: ReplayRecording,
    eurusd: CsvFixture,
    oracle: StreamOracle,
    internal_api: GatewayApi,
    stack_config: StackConfig,
    host_facts: HostFacts,
    settings: Settings,
) -> None:
    """History never passes the cursor; the internal endpoint serves the whole fixture; it is not public."""
    for snapshot in recording.snapshots:
        _history_limited_to_cursor(snapshot, eurusd, oracle)
    reader = ImportedReader(internal_api, stack_config.instrument)
    end = eurusd.last_time + timedelta(minutes=1)
    difference = CandleComparison.difference(reader.range("M1", eurusd.first_time, end), eurusd.rows)
    assert difference is None, f"internal M1: {difference}"
    for timeframe in AGGREGATED:
        served = reader.range(timeframe, eurusd.first_time - timedelta(hours=1), end)
        difference = CandleComparison.difference(served, oracle.closed(timeframe))
        assert difference is None, f"internal {timeframe}: {difference}"
    unknown = ImportedReader(internal_api, UNKNOWN_INSTRUMENT).reply(
        "M1", **{"from": format_utc(eurusd.first_time), "to": format_utc(end)}
    )
    assert (unknown.status_code, unknown.body.get("code")) == (404, "NOT_FOUND"), unknown.body
    _internal_path_is_not_public(settings, stack_config, eurusd, host_facts)


def _internal_path_is_not_public(
    settings: Settings, stack_config: StackConfig, eurusd: CsvFixture, host_facts: HostFacts
) -> None:
    query = {
        "instrument": stack_config.instrument,
        "timeframe": "M1",
        "from": format_utc(eurusd.first_time),
        "to": format_utc(eurusd.last_time),
    }
    for name, base in (("gateway", settings.gateway_url), ("web", settings.web_url)):
        answer = httpx.get(f"{base}{IMPORTED_PATH}", params=query, timeout=10.0)
        serves_candles = "json" in answer.headers.get("content-type", "") and '"items"' in answer.text
        assert not serves_candles, f"{name} serves {IMPORTED_PATH}: HTTP {answer.status_code}"
    inspection = StackInspection(host_facts.json("inspect-replay.json"))
    for service, container in inspection.containers.items():
        published = {port for _, port in container.published_ports}
        assert published <= PortPlan.from_environment().ports_of(service), (
            f"{service} publishes {published}, which includes a port of market-data"
        )
    assert not inspection.containers["market-data"].published_ports, "market-data publishes a port"


def _history_limited_to_cursor(snapshot: Snapshot, eurusd: CsvFixture, oracle: StreamOracle) -> None:
    cursor = snapshot.cursor_after
    for variant, grouped in (("to=far future", snapshot.with_to), ("no to", snapshot.without_to)):
        for timeframe, items in grouped.items():
            for item in items:
                opened = parse_utc(str(item["open_time"]))
                assert opened <= cursor, (
                    f"{variant} {timeframe}: candle {item['open_time']} is later than the cursor {cursor}"
                )
                if timeframe == "M1":
                    continue
                if item["is_closed"]:
                    last_slot = opened + timedelta(minutes=MINUTES[timeframe] - 1)
                    assert last_slot <= cursor or _gap_closed(opened, timeframe, cursor), (
                        f"{variant} {timeframe}: closed candle {item['open_time']} "
                        f"holds minutes after {cursor}"
                    )
                else:
                    _open_aggregate_matches(item, timeframe, snapshot, eurusd, oracle)
    _closed_aggregates_equal_oracle(snapshot, oracle)


def _gap_closed(opened: datetime, timeframe: str, cursor: datetime) -> bool:
    """A candle closed by a later interval's first candle: the cursor has passed the end of its interval."""
    return opened + timedelta(minutes=MINUTES[timeframe]) <= cursor


def _open_aggregate_matches(
    item: JsonObject, timeframe: str, snapshot: Snapshot, eurusd: CsvFixture, oracle: StreamOracle
) -> None:
    opened = parse_utc(str(item["open_time"]))
    candidates = [
        oracle.aggregate_of(timeframe, opened, eurusd.up_to(row.open_time))
        for row in eurusd.rows
        if snapshot.cursor_before <= row.open_time <= snapshot.cursor_after
    ]
    served = OracleCandle.from_json(item).as_tuple()
    assert any(c is not None and c.as_tuple() == served for c in candidates), (
        f"{timeframe} candle {item['open_time']} in progress does not equal an aggregate "
        "of the rows up to the cursor"
    )


def _closed_aggregates_equal_oracle(snapshot: Snapshot, oracle: StreamOracle) -> None:
    for timeframe in AGGREGATED:
        expected = {c.open_time: c for c in oracle.closed(timeframe)}
        for item in snapshot.with_to[timeframe]:
            if not item["is_closed"]:
                continue
            opened = parse_utc(str(item["open_time"]))
            assert opened in expected, f"{timeframe} candle {item['open_time']} does not exist in the oracle"
            assert OracleCandle.from_json(item).as_tuple() == expected[opened].as_tuple(), (
                f"{timeframe} {item['open_time']}: {item}"
            )


def test_AC_I3_06(reader: CandleReader, oracle: StreamOracle, sources: SourceReader) -> None:
    """After `finished`, M5, M15 and H1 are exactly the oracle's candles, gaps included."""
    assert sources.read()["state"] == "finished"
    for timeframe in AGGREGATED:
        served = reader.history(timeframe)
        difference = CandleComparison.difference(served, oracle.closed(timeframe))
        assert difference is None, f"{timeframe}: {difference}"
        assert all(item["is_closed"] for item in served), f"{timeframe}: a candle is still open"


def test_AC_I3_07(recording: ReplayRecording, oracle: StreamOracle, eurusd: CsvFixture) -> None:
    """Stream rules on market.candles.v1 over the whole replay."""
    messages = recording.messages
    assert messages, "the topic recorded nothing"
    assert recording.messages_after_settle == 0, (
        f"{recording.messages_after_settle} messages after the last candle"
    )
    _sequences_and_times_increase(messages)
    _m1_before_aggregates_in_order(messages)
    _closed_candles_equal_oracle(messages, oracle)
    _aggregate_closes_after_its_minutes(messages)


def _key(message: object) -> str:
    return str(message.record.key)  # type: ignore[attr-defined]


def _sequences_and_times_increase(messages: list) -> None:  # type: ignore[type-arg]
    last_sequence: dict[str, int] = {}
    last_time: dict[str, str] = {}
    closed_at: dict[tuple[str, str], bool] = {}
    for message in messages:
        key, payload = _key(message), message.payload
        assert key == f"{payload['instrument']}:{payload['timeframe']}", f"key {key} does not match {payload}"
        assert payload["sequence"] > last_sequence.get(key, 0), (
            f"sequence of {key} does not increase at {payload}"
        )
        last_sequence[key] = payload["sequence"]
        assert payload["open_time"] >= last_time.get(key, ""), f"open_time of {key} goes back at {payload}"
        last_time[key] = payload["open_time"]
        candle = (key, payload["open_time"])
        assert not closed_at.get(candle), (
            f"{key} {payload['open_time']}: a version follows its closed version"
        )
        closed_at[candle] = payload["is_closed"]
        if payload["timeframe"] == "M1":
            assert message.body["type"] == "candle.closed", f"M1 message {payload} is not candle.closed"


def _m1_before_aggregates_in_order(messages: list) -> None:  # type: ignore[type-arg]
    rank = -1
    seen_m1 = False
    for message in messages:
        timeframe = message.payload["timeframe"]
        if timeframe == "M1":
            rank, seen_m1 = -1, True
            continue
        assert seen_m1, "an aggregate was published before any M1 candle"
        assert TIMEFRAME_RANK[timeframe] >= rank, (
            f"{timeframe} {message.payload['open_time']} follows a coarser timeframe in the same minute"
        )
        rank = TIMEFRAME_RANK[timeframe]


def _closed_candles_equal_oracle(messages: list, oracle: StreamOracle) -> None:  # type: ignore[type-arg]
    for timeframe in AGGREGATED:
        got = [
            OracleCandle.from_json(m.payload)
            for m in messages
            if m.payload["timeframe"] == timeframe and m.payload["is_closed"]
        ]
        expected = oracle.closed(timeframe)
        assert [c.as_tuple() for c in got] == [c.as_tuple() for c in expected], (
            f"{timeframe}: the closed candles published differ from the oracle "
            f"({len(got)} against {len(expected)})"
        )


def _aggregate_closes_after_its_minutes(messages: list) -> None:  # type: ignore[type-arg]
    m1_times = {m.payload["open_time"] for m in messages if m.payload["timeframe"] == "M1"}
    published: set[str] = set()
    for message in messages:
        payload = message.payload
        if payload["timeframe"] == "M1":
            published.add(payload["open_time"])
            continue
        if not payload["is_closed"]:
            continue
        start = parse_utc(payload["open_time"])
        window = [
            format_utc(start + timedelta(minutes=minute))
            for minute in range(MINUTES[payload["timeframe"]])
            if format_utc(start + timedelta(minutes=minute)) in m1_times
        ]
        missing = [time for time in window if time not in published]
        assert not missing, (
            f"{payload['timeframe']} {payload['open_time']} closed before its M1 candles {missing[:3]}"
        )
