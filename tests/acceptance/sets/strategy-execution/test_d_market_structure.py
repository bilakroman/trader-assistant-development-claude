"""Checks of the strategy-execution set for the strategy `market-structure` (AC-I7-08; docs/acceptance-i7.md).

A run of `market-structure` (main timeframe M1, extra M3, M5, H1) starts in the middle of the oracle's
stream: the warm-up reads the month before the start from the market-data stub, the live candles are
published straight to `market.candles.v1`, and the events are read from `strategy.events.v1`. Every event is
validated against the current event schema by `RunEventStream`; here the fields of the module are checked:
`event_time` is the minute of the event (MS-39, MS-40), `details.timeframe` is the timeframe the event
relates to, `marker_id` and `marker_action` are present on every event, and an `update` or a `hide` names a
marker created before it in the same run (streams.md, events rule 6).
"""

from __future__ import annotations

import re
import time
import uuid
from datetime import datetime, timedelta

import pytest

from acceptance.executorset import ExecutorRun, ManagementPlayer, MarketPlayer, RunEventStream
from acceptance.jsontypes import JsonObject
from acceptance.oracle import parse_utc

INSTRUMENT = "EURUSD"
STRATEGY_ID = "market-structure"
MAIN_TIMEFRAME = "M1"
MARKED_TIMEFRAMES = {"H1", "M5", "M3"}
MARKER_ACTIONS = {"create", "update", "hide"}
RUNNING_WITHIN_S = 60.0
STOPPED_WITHIN_S = 10.0
EVENTS_TIMEOUT_S = 120.0
# 20 closed H1 candles of the fixture precede the start (the ATR needs 14); the live part is four hours.
START_AFTER = datetime.fromisoformat("2025-03-10T18:00:00+00:00")
END_AFTER = datetime.fromisoformat("2025-03-10T22:00:00+00:00")
MARKER_ID_PATTERN = re.compile(r"^(H1|M5|M3):")


class MarkerEventChecks:
    """What every event of the module must show, run by run."""

    def __init__(self, events: list[JsonObject], run_id: str, last_minute: datetime) -> None:
        """Check `events` of run `run_id`; no event may be later than `last_minute` (no look-ahead)."""
        self._events = events
        self._run_id = run_id
        self._last_minute = last_minute

    def assert_all(self) -> None:
        """Run every check."""
        self._sequence_and_identity()
        self._time_and_timeframe()
        self._marker_life()

    def timeframes(self) -> set[str]:
        """The timeframes the events relate to."""
        return {str(event["details"]["timeframe"]) for event in self._events}

    def _sequence_and_identity(self) -> None:
        assert [int(e["sequence"]) for e in self._events] == list(range(1, len(self._events) + 1)), "gaps"
        assert [str(e["event_id"]) for e in self._events] == [
            str(uuid.uuid5(uuid.UUID(self._run_id), str(e["sequence"]))) for e in self._events
        ], "event_id is not UUIDv5(run_id, sequence)"
        assert all(e["strategy_id"] == STRATEGY_ID for e in self._events), "an event of another strategy"
        assert all(e["details"]["instrument"] == INSTRUMENT for e in self._events), "another instrument"

    def _time_and_timeframe(self) -> None:
        for event in self._events:
            moment = parse_utc(str(event["event_time"]))
            assert moment.second == 0 and moment.microsecond == 0, f"event_time is not a minute: {event}"
            assert moment <= self._last_minute, f"an event looks ahead of the stream: {event}"
            timeframe = str(event["details"]["timeframe"])
            assert timeframe in MARKED_TIMEFRAMES, f"event timeframe {timeframe} is not H1, M5 or M3: {event}"
            assert str(event["type"]) == "MARKER", f"the module gives markers only: {event}"

    def _marker_life(self) -> None:
        created: dict[str, str] = {}
        hidden: set[str] = set()
        for event in self._events:
            details = event["details"]
            marker_id, action = details.get("marker_id"), details.get("marker_action")
            assert marker_id and action in MARKER_ACTIONS, f"marker fields missing or wrong: {event}"
            assert MARKER_ID_PATTERN.match(str(marker_id)), f"marker_id without its timeframe: {event}"
            assert str(marker_id).split(":")[0] == details["timeframe"], (
                f"marker of another timeframe: {event}"
            )
            if action == "create":
                created[str(marker_id)] = str(details["timeframe"])
                hidden.discard(str(marker_id))
                continue
            assert marker_id in created, f"{action} of a marker that was not created: {event}"
            assert marker_id not in hidden, f"{action} of a hidden marker: {event}"
            if action == "hide":
                hidden.add(str(marker_id))


class StructureRun(ExecutorRun):
    """A run of `market-structure`: its main timeframe is M1."""

    def start(self) -> None:
        """Send run.start with the timeframe M1."""
        self.sent_at = time.monotonic()
        self._management.start(self.run_id, STRATEGY_ID, INSTRUMENT, MAIN_TIMEFRAME)


@pytest.mark.kind("behaviour")
def test_AC_I7_08_market_structure_events_have_time_timeframe_and_marker_fields(
    management: ManagementPlayer, market: MarketPlayer, events: RunEventStream
) -> None:
    """A run of `market-structure` publishes valid marker events with the minute, the timeframe and the marker
    fields of the module; the warm-up shows the state of all three timeframes."""
    feed = market.feed
    start = feed.boundary_after(START_AFTER)
    end = feed.boundary_after(END_AFTER)
    last_minute = feed.last_m1_before(end)
    assert last_minute is not None and start < end
    market.replay_from(start)
    run = StructureRun(management, STRATEGY_ID, INSTRUMENT)
    run.start_running(RUNNING_WITHIN_S)
    try:
        warm_up = events.settled(run.run_id, 1, EVENTS_TIMEOUT_S)
        assert warm_up, "the warm-up showed no marker"
        assert all(e["details"]["marker_action"] == "create" for e in warm_up), (
            "the warm-up shows its state by create"
        )
        market.advance_to(end)
        published = events.settled(run.run_id, len(warm_up) + 1, EVENTS_TIMEOUT_S)
    finally:
        run.stop(STOPPED_WITHIN_S)
    checks = MarkerEventChecks(published, run.run_id, last_minute)
    checks.assert_all()
    assert checks.timeframes() == MARKED_TIMEFRAMES, f"timeframes seen: {sorted(checks.timeframes())}"
    assert len(published) > len(warm_up), "the live part of the run changed no marker"
    assert timedelta(0) < last_minute - parse_utc(str(warm_up[0]["event_time"])), (
        "the warm-up shows no history"
    )
