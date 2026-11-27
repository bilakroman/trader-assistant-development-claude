"""Checks of the strategy-execution set: runs and their events (docs/design-i4.md, "Where the existing checks
go").

The checks play strategy-management on RabbitMQ (run commands, executor statuses) and market-data (the stub
serves the warm-up history at the replay position, the oracle's candles are published straight to
market.candles.v1, rule 4 of "Service sets"); the events are read from strategy.events.v1. Moved parts (the
rest of each check stays in its other sets):
- AC-I2-06, executor part: `running` within 10 s of the start; events sequence 1, 2, ... without gaps,
  timeframe M5, event_time = open_time of every fifth closed M5 candle since the run started (old test:
  checks/test_i2_runs.py::test_AC_I2_06); the iteration 1 event rules of AC-I1-04 (no two events share
  event_id) are applied too.
- AC-I2-07, executor part: stop -> `stopped` within 10 s, no event of the old run after `stopped`, the new
  run's first event has sequence 1 (old test: checks/test_i2_runs.py::test_AC_I2_07).
- AC-I3-11, events part: the events of each of the five demo strategies equal the oracle exactly; the
  whole fixture is fed as the closed M5 and H1 candles the runs read (rule 1 of market.candles.v1 allows
  zero updates), the full stream with updates and the other keys is fed by the other checks (old test:
  checks/test_i3_runs.py::test_AC_I3_11, test_AC_I3_11_event_types).
- AC-I3-12: warm-up and no look-ahead, demo-message and demo-h1-direction started at 2025-03-09 22:30 (old
  test: checks/test_i3_runs.py::test_AC_I3_12).
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime, timedelta

from acceptance.executorset import ExecutorRun, ManagementPlayer, MarketPlayer, RunEventStream, RunExpectation
from acceptance.i3runs import StoredEventChecks
from acceptance.oracle import (
    DEMO_H1_DIRECTION,
    DEMO_MESSAGE,
    EVERY_FIFTH,
    STRATEGY_IDS,
    format_utc,
    parse_utc,
)
from acceptance.setconfig import SetSettings

INSTRUMENT = "EURUSD"
MAIN_TIMEFRAME = "M5"
RUNNING_WITHIN_S = 10.0
STOPPED_WITHIN_S = 10.0
EVENTS_TIMEOUT_S = 150.0
EVENT_EVERY = 5
M5_CANDLES_OBSERVED = 30
STOP_AFTER_M5 = 10
AFTER_STOP_M5 = 30
QUIET_CANDLES = 6
NEW_RUN_M5 = 5
EVENT_TYPES = {"BUY", "SELL", "MESSAGE", "MARKER"}
WARMUP_STRATEGIES = (DEMO_MESSAGE, DEMO_H1_DIRECTION)
WARMUP_CURSOR = datetime(2025, 3, 9, 22, 30, tzinfo=UTC)
WARMUP_END = datetime(2025, 3, 10, 4, 5, tzinfo=UTC)
ONE_HOUR = timedelta(hours=1)
# The keys every demo strategy reads (main M5, extra H1); AC-I3-11 feeds only their closed candles.
RUN_KEYS = frozenset({"M5", "H1"})


def test_AC_I2_06_running_and_every_fifth_closed_m5(
    management: ManagementPlayer, market: MarketPlayer, events: RunEventStream
) -> None:
    """The run answers `running` within 10 s and marks every fifth closed M5 candle since it started."""
    feed = market.feed
    market.replay_from(0)
    run = ExecutorRun(management, EVERY_FIFTH, INSTRUMENT)
    running = run.start_running(RUNNING_WITHIN_S)
    try:
        assert running.received_at - run.sent_at <= RUNNING_WITHIN_S, "the run needed more than 10 s to run"
        end = feed.boundary_after_closed_main(0, M5_CANDLES_OBSERVED)
        market.advance_to(end)
        closed = feed.closed_main_times(0, end)
        expected_times = closed[EVENT_EVERY - 1 :: EVENT_EVERY]
        published = events.settled(run.run_id, len(expected_times), EVENTS_TIMEOUT_S)
        assert [int(e["sequence"]) for e in published] == list(range(1, len(published) + 1)), "gaps"
        assert all(e["details"]["timeframe"] == MAIN_TIMEFRAME for e in published), "an event is not on M5"
        assert [str(e["event_time"]) for e in published] == expected_times, (
            f"event times {[e['event_time'] for e in published]}, every fifth closed M5: {expected_times}"
        )
        identifiers = [str(e["event_id"]) for e in published]
        assert len(set(identifiers)) == len(identifiers), "two events share an event_id"
        assert identifiers == [
            str(uuid.uuid5(uuid.UUID(run.run_id), str(e["sequence"]))) for e in published
        ], "event_id is not UUIDv5(run_id, sequence)"
    finally:
        run.stop(STOPPED_WITHIN_S)


def test_AC_I2_07_stop_publishes_nothing_more_and_next_run_starts_at_one(
    set_settings: SetSettings, management: ManagementPlayer, market: MarketPlayer, events: RunEventStream
) -> None:
    """`stopped` within 10 s, no event of the stopped run afterwards; the next run starts with sequence 1."""
    feed = market.feed
    market.replay_from(0)
    old = ExecutorRun(management, EVERY_FIFTH, INSTRUMENT)
    old.start_running(RUNNING_WITHIN_S)
    middle = feed.boundary_after_closed_main(0, STOP_AFTER_M5)
    market.advance_to(middle)
    events.settled(old.run_id, STOP_AFTER_M5 // EVENT_EVERY, EVENTS_TIMEOUT_S)
    asked = time.monotonic()
    stopped = old.stop(STOPPED_WITHIN_S)
    assert (stopped.state, stopped.reason) == ("stopped", "user_request"), stopped.body
    assert stopped.received_at - asked <= STOPPED_WITHIN_S, "stopped arrived later than 10 s"
    at_stop = len(events.of(old.run_id))
    market.advance_to(feed.boundary_after_closed_main(feed.position, AFTER_STOP_M5))
    time.sleep(QUIET_CANDLES * set_settings.candle_interval_s)
    late = events.of(old.run_id)[at_stop:]
    assert not late, f"{len(late)} events of the stopped run were published after 'stopped'"
    new = ExecutorRun(management, EVERY_FIFTH, INSTRUMENT)
    assert new.run_id != old.run_id
    new.start_running(RUNNING_WITHIN_S)
    try:
        market.advance_to(feed.boundary_after_closed_main(feed.position, NEW_RUN_M5))
        first = events.settled(new.run_id, 1, EVENTS_TIMEOUT_S)
        assert first and int(first[0]["sequence"]) == 1, f"first event of the new run: {first[:1]}"
    finally:
        new.stop(STOPPED_WITHIN_S)


def test_AC_I3_11_events_of_each_demo_strategy_equal_the_oracle(
    management: ManagementPlayer, market: MarketPlayer, events: RunEventStream
) -> None:
    """Each demo strategy on the whole fixture: its events equal the oracle exactly; every type is seen."""
    feed = market.feed
    seen_types: set[str] = set()
    for strategy in STRATEGY_IDS:
        market.replay_from(0)
        run = ExecutorRun(management, strategy, INSTRUMENT)
        run.start_running(RUNNING_WITHIN_S)
        try:
            market.advance_closed_to(feed.end, RUN_KEYS)
            expected = [event.as_tuple() for event in RunExpectation(feed, strategy).events(0, feed.end)]
            published = events.settled(run.run_id, len(expected), EVENTS_TIMEOUT_S)
        finally:
            run.stop(STOPPED_WITHIN_S)
        assert published, f"{strategy}: the run published no event"
        StoredEventChecks.common_fields(published, strategy, INSTRUMENT)
        assert RunExpectation.published(published) == expected, (
            f"{strategy}: the events differ from the oracle "
            f"({len(published)} published, {len(expected)} expected)"
        )
        seen_types |= {str(event["type"]) for event in published}
    assert seen_types >= EVENT_TYPES, f"event types never seen: {sorted(EVENT_TYPES - seen_types)}"


def test_AC_I3_12_warm_up_and_no_look_ahead(
    management: ManagementPlayer, market: MarketPlayer, events: RunEventStream
) -> None:
    """A run started in the middle of the data warms up from history and never looks ahead."""
    feed = market.feed
    start = feed.boundary_after(WARMUP_CURSOR)
    end = feed.boundary_after(WARMUP_END)
    cursor = feed.last_m1_before(start)
    assert cursor is not None
    for strategy in WARMUP_STRATEGIES:
        market.replay_from(start)
        run = ExecutorRun(management, strategy, INSTRUMENT)
        run.start_running(RUNNING_WITHIN_S)
        expectation = RunExpectation(feed, strategy)
        try:
            market.advance_to(end)
            expected = [event.as_tuple() for event in expectation.events(start, end)]
            published = events.settled(run.run_id, len(expected), EVENTS_TIMEOUT_S)
        finally:
            run.stop(STOPPED_WITHIN_S)
        assert published, f"{strategy}: no event between {cursor} and {WARMUP_END}"
        StoredEventChecks.common_fields(published, strategy, INSTRUMENT)
        assert RunExpectation.published(published) == expected, (
            f"{strategy}: the events differ from the oracle with warm-up history "
            f"({len(published)} published, {len(expected)} expected)"
        )
        first_candle = expectation.first_live_time(start)
        times = StoredEventChecks.times(published)
        assert min(times) >= first_candle, (
            f"an event is earlier than the first candle of the run {first_candle}"
        )
        first = parse_utc(str(published[0]["event_time"]))
        triggering = expectation.h1_before(first)
        assert triggering is not None and triggering + ONE_HOUR > cursor, (
            f"{strategy}: the first event belongs to the H1 candle {triggering}, which was already closed "
            f"when the run started (cursor {format_utc(cursor)})"
        )
