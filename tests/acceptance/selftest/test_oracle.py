"""The oracle against the hand-checked properties of the fixture (no Docker, no stack; moved from checks/)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from acceptance.oracle import (
    DEMO_BUY,
    DEMO_H1_DIRECTION,
    DEMO_MESSAGE,
    CsvFixture,
    StrategyOracle,
    StreamOracle,
    closed_m5_indexes,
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


def test_selfcheck_gaps_stay_gaps(stream: StreamOracle) -> None:
    """The missing hour has no H1 candle, the weekend is a gap, and every aggregate is closed."""
    h1 = {c.open_time for c in stream.closed("H1")}
    assert MISSING_HOUR not in h1 and LAST_M5_MISSING_HOUR in h1 and FRIDAY_LAST_HOUR in h1
    assert len(h1) == 41
    assert all(m.closed or m.candle.timeframe != "M1" for m in stream.messages)
    last_hour = next(c for c in stream.closed("H1") if c.open_time == LAST_M5_MISSING_HOUR)
    assert last_hour.window.total_seconds() == 3600


def test_selfcheck_aggregate_matches_its_minutes(eurusd_rows: CsvFixture, stream: StreamOracle) -> None:
    """The first M5 candle of the file is the aggregate of its five minutes."""
    rows = eurusd_rows.rows
    first = stream.closed("M5")[0]
    assert first.open == rows[0].open and first.close == rows[4].close
    assert first.high == max(r.high for r in rows[:5]) and first.low == min(r.low for r in rows[:5])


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
