"""Runs of the demo strategies on a replay: starting them at a known place and judging their events."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from acceptance.bridge import HostBridge
from acceptance.candlereader import CandleReader, SourceReader
from acceptance.jsontypes import JsonObject
from acceptance.oracle import (
    ExpectedEvent,
    OracleMessage,
    StrategyOracle,
    closed_m5_indexes,
    format_utc,
    parse_utc,
)
from acceptance.polling import Poller
from acceptance.runs import RunApi

RESTART_OPERATION = "market-data-restart"
BRIDGE_TIMEOUT_S = 180.0
FIRST_CANDLE_TIMEOUT_S = 120.0
RUNNING_TIMEOUT_S = 90.0
FINISH_TIMEOUT_S = 300.0
SETTLE_INTERVAL_S = 2.0
EVENTS_TIMEOUT_S = 150.0
POLL_S = 0.1
RUNNING_CURSOR_SLACK = timedelta(minutes=10)
ACTIVE_STATES = ("starting", "running", "stopping")
TUPLE_TYPES_WITHOUT_PRICE = ("MARKER", "MESSAGE")


@dataclass(frozen=True)
class RunStart:
    """Where the replay was when the run was requested and when it reported `running`."""

    run_id: str
    cursor_before: datetime
    cursor_when_running: datetime


class RunDriver:
    """Starts runs against a replay and waits for the end of the data."""

    def __init__(self, bridge: HostBridge, sources: SourceReader, runs: RunApi, instrument: str) -> None:
        """Collaborators of one check."""
        self._bridge = bridge
        self._sources = sources
        self._runs = runs
        self._instrument = instrument

    def restart_replay(self) -> None:
        """Restart market-data (the replay begins again) without waiting for its readiness."""
        self._bridge.request(RESTART_OPERATION, BRIDGE_TIMEOUT_S)

    def wait_for_cursor(self, minimum: datetime | None = None) -> datetime:
        """Wait until the cursor exists (and has reached `minimum`); return it."""

        def probe() -> datetime | None:
            try:
                cursor = self._sources.cursor()
            except AssertionError:
                return None
            if cursor is None or (minimum is not None and cursor < minimum):
                return None
            return cursor

        return Poller(POLL_S).until(probe, FIRST_CANDLE_TIMEOUT_S, "the replay cursor")

    def start_after_restart(self, minimum: datetime | None = None) -> RunStart:
        """Stop any run, restart the replay and press start once the cursor has reached `minimum`."""
        self._runs.ensure_stopped()
        self.restart_replay()
        return self.start_at(minimum)

    def start_at(self, minimum: datetime | None = None) -> RunStart:
        """POST a run once the cursor has reached `minimum`; wait for `running`."""
        before = self.wait_for_cursor(minimum)
        reply = self._runs.start(self._instrument)
        assert reply.status_code == 202, f"POST /api/v1/runs answered {reply.status_code}: {reply.body}"
        run_id = str(reply.body["run_id"])

        def running() -> bool | None:
            run = self._runs.get(run_id)
            assert run["state"] in ("starting", "running"), f"the run is {run['state']}: {run}"
            return True if run["state"] == "running" else None

        Poller(POLL_S).until(running, RUNNING_TIMEOUT_S, "the run to be running")
        cursor = self._sources.cursor()
        return RunStart(run_id, before, cursor if cursor is not None else before)

    def wait_finished(self) -> None:
        """Wait until the replay reports `finished`."""
        Poller(POLL_S).until(
            lambda: True if self._sources.read()["state"] == "finished" else None,
            FINISH_TIMEOUT_S,
            "the replay to finish",
        )

    def events_matching(
        self, run_id: str, matcher: EventMatcher, start: RunStart, upto: datetime | None = None
    ) -> tuple[list[JsonObject], EventMatch]:
        """The stored events once they equal the oracle's (the run may lag the replay) and stop changing.

        Without a match the events of the last look and the closest difference are returned after the timeout.
        """
        deadline = time.monotonic() + EVENTS_TIMEOUT_S
        while True:
            events = self._runs.events(run_id)
            match = matcher.find(events, start, upto)
            if match.start_index is not None:
                time.sleep(SETTLE_INTERVAL_S)
                if self._runs.events(run_id) == events:
                    return events, match
            elif time.monotonic() > deadline:
                return events, match
            time.sleep(SETTLE_INTERVAL_S)


@dataclass(frozen=True)
class EventMatch:
    """The result of looking for the first live candle that explains the stored events."""

    start_index: int | None
    start_time: datetime | None
    closest_difference: str


class EventMatcher:
    """Finds a first live candle, inside the possible start window, whose events equal the stored ones."""

    def __init__(
        self, messages: list[OracleMessage], strategy_id: str, decimal_places: int, instrument: str
    ) -> None:
        """Use the oracle stream; prices are rounded to decimal_places."""
        self._messages = messages
        self._oracle = StrategyOracle(strategy_id, decimal_places)
        self._instrument = instrument

    def find(self, stored: list[JsonObject], start: RunStart, upto: datetime | None = None) -> EventMatch:
        """Look through every closed M5 candle that closed after the request and began before `running`.

        With `upto` only the events up to that event time are compared (a run that was stopped early).
        """
        limit = None if upto is None else format_utc(upto)
        wanted = [
            t for t in (self.stored_tuple(event) for event in stored) if limit is None or str(t[3]) <= limit
        ]
        closest = "no candidate start inside the window"
        best_common = -1
        for index in closed_m5_indexes(self._messages):
            candle = self._messages[index].candle
            if (
                candle.last_minute <= start.cursor_before
                or candle.open_time > start.cursor_when_running + RUNNING_CURSOR_SLACK
            ):
                continue
            expected = [
                t
                for t in (event.as_tuple() for event in self._oracle.events(self._messages, index))
                if limit is None or str(t[3]) <= limit
            ]
            if expected == wanted:
                return EventMatch(index, candle.open_time, "")
            common = self._common_prefix(expected, wanted)
            if common > best_common:
                best_common = common
                closest = self._describe(candle.open_time, expected, wanted, common)
        return EventMatch(None, None, closest)

    def expected_from(self, start_index: int) -> list[ExpectedEvent]:
        """The expected events of the run that started at the given closed M5 message."""
        return self._oracle.events(self._messages, start_index)

    @staticmethod
    def stored_tuple(event: JsonObject) -> tuple[object, ...]:
        """A stored event in the form of ExpectedEvent.as_tuple."""
        details = event.get("details", {})

        def decimal(name: str) -> str | None:
            return None if details.get(name) is None else str(Decimal(str(details[name])).normalize())

        price = None if event["type"] in TUPLE_TYPES_WITHOUT_PRICE else decimal("price")
        return (
            event["sequence"],
            event["type"],
            event["content"]["text"],
            event["event_time"],
            price,
            decimal("stop_loss"),
            decimal("take_profit"),
        )

    @staticmethod
    def _common_prefix(left: list[tuple[object, ...]], right: list[tuple[object, ...]]) -> int:
        count = 0
        for one, other in zip(left, right, strict=False):
            if one != other:
                break
            count += 1
        return count

    @staticmethod
    def _describe(
        start: datetime, expected: list[tuple[object, ...]], wanted: list[tuple[object, ...]], common: int
    ) -> str:
        left = expected[common] if common < len(expected) else None
        right = wanted[common] if common < len(wanted) else None
        return (
            f"closest start {format_utc(start)}: {common} events agree, then expected {left} "
            f"but stored {right} "
            f"({len(expected)} expected, {len(wanted)} stored)"
        )


class StoredEventChecks:
    """Properties of stored events that do not depend on the oracle."""

    @staticmethod
    def common_fields(events: list[JsonObject], strategy_id: str, instrument: str) -> None:
        """sequence 1..n, strategy, instrument and timeframe M5 on every event."""
        assert [e["sequence"] for e in events] == list(range(1, len(events) + 1)), "sequences are not 1..n"
        for event in events:
            assert event["strategy_id"] == strategy_id, event
            assert event["details"]["instrument"] == instrument, event
            assert event["details"]["timeframe"] == "M5", event

    @staticmethod
    def times(events: list[JsonObject]) -> list[datetime]:
        """event_time of every event."""
        return [parse_utc(str(e["event_time"])) for e in events]


class CandlePrecision:
    """The number of decimal places the stack gives to prices (the oracle rounds strategy prices to it)."""

    @staticmethod
    def of(reader: CandleReader) -> int:
        """Decimal places of the close of the latest M5 candle."""
        close = str(reader.latest("M5", 1)[0]["close"])
        return len(close.split(".")[1]) if "." in close else 0
