"""The oracle against the hand-checked properties of the fixture (no Docker, no stack; moved from checks/)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from acceptance.oracle import (
    AGGREGATED_WITH_M3,
    DEMO_BUY,
    DEMO_H1_DIRECTION,
    DEMO_MESSAGE,
    CsvFixture,
    StrategyOracle,
    StreamOracle,
    closed_m5_indexes,
    format_utc,
    parse_utc,
)

PLACES = 5
MISSING_HOUR = datetime(2025, 3, 10, 1, 0, tzinfo=UTC)
LAST_M5_MISSING_HOUR = datetime(2025, 3, 10, 3, 0, tzinfo=UTC)
FRIDAY_LAST_HOUR = datetime(2025, 3, 7, 21, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def eurusd_rows(suite_dir: Path) -> CsvFixture:
    """The EURUSD fixture file of the repository."""
    return CsvFixture(suite_dir.parent / "fixtures" / "histdata" / "EURUSD_M1_utc.csv")


@pytest.fixture(scope="module")
def stream(eurusd_rows: CsvFixture) -> StreamOracle:
    """The stream of the EURUSD fixture."""
    return StreamOracle(eurusd_rows.rows)


@pytest.mark.kind("tool")
def test_selfcheck_gaps_stay_gaps(stream: StreamOracle) -> None:
    """The missing hour has no H1 candle, the weekend is a gap, and every aggregate is closed."""
    h1 = {c.open_time for c in stream.closed("H1")}
    assert MISSING_HOUR not in h1 and LAST_M5_MISSING_HOUR in h1 and FRIDAY_LAST_HOUR in h1
    assert len(h1) == 41
    assert all(m.closed or m.candle.timeframe != "M1" for m in stream.messages)
    last_hour = next(c for c in stream.closed("H1") if c.open_time == LAST_M5_MISSING_HOUR)
    assert last_hour.window.total_seconds() == 3600


@pytest.mark.kind("tool")
def test_selfcheck_aggregate_matches_its_minutes(eurusd_rows: CsvFixture, stream: StreamOracle) -> None:
    """The first M5 candle of the file is the aggregate of its five minutes."""
    rows = eurusd_rows.rows
    first = stream.closed("M5")[0]
    assert first.open == rows[0].open and first.close == rows[4].close
    assert first.high == max(r.high for r in rows[:5]) and first.low == min(r.low for r in rows[:5])


@pytest.mark.kind("tool")
def test_selfcheck_strategies_start_with_warm_up(stream: StreamOracle) -> None:
    """A run that starts late emits nothing for the H1 candle that was already closed."""
    indexes = list(closed_m5_indexes(stream.messages))
    from_start = StrategyOracle(DEMO_MESSAGE, PLACES).events(stream.messages, indexes[0])
    late = StrategyOracle(DEMO_MESSAGE, PLACES).events(stream.messages, indexes[20])
    assert from_start and late and len(late) <= len(from_start)
    assert late[0].event_time > stream.closed("M5")[20].open_time
    assert [e.sequence for e in late] == list(range(1, len(late) + 1))
    direction = StrategyOracle(DEMO_H1_DIRECTION, PLACES).events(stream.messages, indexes[0])
    assert {e.type for e in direction} == {"BUY", "SELL"}
    buys = StrategyOracle(DEMO_BUY, PLACES).events(stream.messages, indexes[0])
    assert buys[0].text == "BUY 1" and buys[0].stop_loss is not None


# M3 (iteration 4, streams.md rule 6): candles of the EURUSD fixture computed by hand from its rows,
# (open_time, open, high, low, close). The fixture's gaps: 22:05, 22:14, 22:27, 22:40 .. 22:44 on 2025-03-09,
# the hour 01:00 and 03:55 .. 03:59 on 2025-03-10, and the weekend after 2025-03-07 21:59.
M3_BY_HAND = {
    "2025-03-07T20:00:00Z": ("1.08", "1.08017", "1.07915", "1.07916"),
    "2025-03-07T21:57:00Z": ("1.08248", "1.08304", "1.08238", "1.08291"),
    # 22:05 missing (the last minute): closed by the M1 candle of 22:06.
    "2025-03-09T22:03:00Z": ("1.0832", "1.08362", "1.083", "1.08316"),
    # 22:14 missing (the last minute).
    "2025-03-09T22:12:00Z": ("1.08189", "1.08213", "1.08162", "1.08201"),
    "2025-03-09T22:24:00Z": ("1.08218", "1.08269", "1.08193", "1.08198"),
    # 22:27 missing (the first minute): open is the open of 22:28.
    "2025-03-09T22:27:00Z": ("1.08167", "1.08216", "1.08159", "1.08193"),
    "2025-03-09T22:36:00Z": ("1.08101", "1.08142", "1.0808", "1.08139"),
    # Only 22:39 of 22:39 .. 22:41; the interval 22:42 has no M1 candle and no M3 candle.
    "2025-03-09T22:39:00Z": ("1.08139", "1.08145", "1.08108", "1.08126"),
    "2025-03-09T22:45:00Z": ("1.08033", "1.0806", "1.08011", "1.08046"),
    "2025-03-10T00:57:00Z": ("1.08619", "1.08653", "1.08588", "1.08601"),
    "2025-03-10T02:00:00Z": ("1.08843", "1.08844", "1.088", "1.08839"),
    "2025-03-10T03:51:00Z": ("1.08816", "1.08825", "1.0874", "1.08758"),
    # Only 03:54; the interval 03:57 has no M1 candle.
    "2025-03-10T03:54:00Z": ("1.08758", "1.0879", "1.08754", "1.08776"),
    "2025-03-10T04:00:00Z": ("1.08828", "1.0885", "1.0882", "1.08831"),
    "2025-03-11T13:57:00Z": ("1.09141", "1.09145", "1.0906", "1.09074"),
}
M3_WITHOUT_CANDLE = (
    "2025-03-09T22:42:00Z",
    "2025-03-10T01:00:00Z",
    "2025-03-10T01:57:00Z",
    "2025-03-10T03:57:00Z",
    "2025-03-08T12:00:00Z",
)
# The distinct intervals of three minutes that hold at least one row of the fixture (counted by hand with a
# one-off script over the CSV, independent of the oracle).
M3_CANDLES_OF_THE_FIXTURE = 818
M3_ORDER = ("M1", "M3", "M5", "M15", "H1")


@pytest.fixture(scope="module")
def stream_with_m3(eurusd_rows: CsvFixture) -> StreamOracle:
    """The stream of iteration 4 (M3 first among the aggregates)."""
    return StreamOracle(eurusd_rows.rows, AGGREGATED_WITH_M3)


@pytest.mark.kind("tool")
def test_selfcheck_m3_candles_equal_the_hand_computed_ones(stream_with_m3: StreamOracle) -> None:
    """The M3 candles at the fixture's edges and gaps equal the hand-computed ones; gaps stay gaps."""
    m3 = {format_utc(c.open_time): c.as_tuple()[1:] for c in stream_with_m3.closed("M3")}
    for opened, prices in M3_BY_HAND.items():
        assert m3.get(opened) == prices, (opened, m3.get(opened), prices)
    assert not set(M3_WITHOUT_CANDLE) & set(m3), sorted(set(M3_WITHOUT_CANDLE) & set(m3))
    assert len(m3) == M3_CANDLES_OF_THE_FIXTURE
    assert all(parse_utc(opened).minute % 3 == 0 for opened in m3)


@pytest.mark.kind("tool")
def test_selfcheck_m3_order_and_closing(stream_with_m3: StreamOracle) -> None:
    """After each M1 message: M3, M5, M15, H1; an M3 missing its last minute closes with the next M1."""
    rank = -1
    for message in stream_with_m3.messages:
        position = M3_ORDER.index(message.candle.timeframe)
        assert position == 0 or position >= rank, message
        rank = position
    times = [(m.candle.timeframe, format_utc(m.candle.open_time), m.closed) for m in stream_with_m3.messages]
    m1_of_2206 = times.index(("M1", "2025-03-09T22:06:00Z", True))
    assert times[m1_of_2206 + 1] == ("M3", "2025-03-09T22:03:00Z", True)
    assert times[m1_of_2206 + 2] == ("M3", "2025-03-09T22:06:00Z", False)
    m1_of_2204 = times.index(("M1", "2025-03-09T22:04:00Z", True))
    assert times[m1_of_2204 + 1] == ("M3", "2025-03-09T22:03:00Z", False)


@pytest.mark.kind("tool")
def test_selfcheck_m3_end_of_data_and_iteration_3_stream(
    eurusd_rows: CsvFixture, stream: StreamOracle
) -> None:
    """Data ending inside an interval closes its M3 candle at the end; without M3 the stream is unchanged."""
    rows = [row for row in eurusd_rows.rows if row.open_time <= parse_utc("2025-03-09T22:04:00Z")]
    short = StreamOracle(rows, AGGREGATED_WITH_M3).messages
    m3_closed = [m for m in short if m.candle.timeframe == "M3" and m.closed]
    assert format_utc(m3_closed[-1].candle.open_time) == "2025-03-09T22:03:00Z"
    assert m3_closed[-1].candle.as_tuple()[1:] == M3_BY_HAND["2025-03-09T22:03:00Z"]
    # The M5 candle of 22:00 closed with its last minute 22:04; the end of the data closes the others in
    # order.
    flushed = [(m.candle.timeframe, m.closed) for m in short[-3:]]
    assert flushed == [("M3", True), ("M15", True), ("H1", True)], flushed
    with_m3 = StreamOracle(eurusd_rows.rows, AGGREGATED_WITH_M3).messages
    assert [m for m in with_m3 if m.candle.timeframe != "M3"] == stream.messages
    assert not any(m.candle.timeframe == "M3" for m in stream.messages)
    with pytest.raises(ValueError, match="not an aggregated timeframe"):
        StreamOracle(rows, ("M1",))
