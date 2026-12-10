"""Unit tests of the run loop, the start-up sequence (subscribe, buffer, warm up, apply) and the catalog."""

from __future__ import annotations

import logging
import uuid
from collections import deque
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest

from application.candle_history import CandleHistory
from application.candle_metrics import TimeframeRole
from application.candle_source import CandleSource
from application.errors import (
    DataRewoundError,
    StartRejectedError,
    TimeframeMismatchError,
    TimeframeNotServedError,
    UnknownStrategyError,
    WarmUpRequestError,
)
from application.event_publisher import EventPublisher
from application.run_exit_code import RunExitCode
from application.run_loop import RunLoop
from application.signals import ReadinessSignal, StopSignal
from application.strategy_catalog import StrategyCatalog
from application.time_range_warm_up_runner import TimeRangeWarmUpRunner
from application.warm_up import WarmUp
from application.warm_up_outcome import WarmUpOutcome
from domain.candle import Candle
from domain.candle_windows import CandleWindows
from domain.demo_message import DemoMessage
from domain.errors import StreamRewoundError
from domain.event_draft import EventContent, EventDetails, EventDraft, EventType, MarkerAction
from domain.every_fifth_candle import EveryFifthCandle
from domain.history_request import HistoryRequest
from domain.run import Run, StrategyEvent
from domain.run_status import StatusReason
from domain.strategy import Strategy
from domain.strategy_context import StrategyContext
from domain.stream_progress import StreamProgress
from domain.time_range_warm_up import TimeRangeWarmUp
from domain.timeframe import Timeframe
from tests.fakes import FakeRangeHistory, FixedStart, RecordingMetrics, unused_time_range_runner
from tests.support import bar
from tests.version_probe import VersionProbe

RUN_ID = uuid.UUID("3fa85f64-5717-4562-b3fc-2c963f66afa6")
FIRST_HOUR = datetime(2025, 1, 2, 9, 0, tzinfo=UTC)
M3_STEP = timedelta(minutes=3)
M5_STEP = timedelta(minutes=5)
M15_STEP = timedelta(minutes=15)
H1_STEP = timedelta(hours=1)


class Journal:
    """Order in which the fakes were used."""

    def __init__(self) -> None:
        self.entries: list[str] = []


class FakeStop(StopSignal):
    def __init__(self) -> None:
        self.stopped = False

    def is_set(self) -> bool:
        return self.stopped


class FakeReadiness(ReadinessSignal):
    def __init__(self, journal: Journal) -> None:
        self._journal = journal
        self.calls = 0

    def mark_ready(self) -> None:
        self.calls += 1
        self._journal.entries.append("ready")


class FakeSource(CandleSource):
    """Hands out its scripted polls (a candle or None), then stops the run on the next poll.

    The partition is assigned once `polls_before_assignment` polls were made.
    """

    def __init__(
        self,
        script: Sequence[Candle | None],
        stop: FakeStop,
        journal: Journal,
        polls_before_assignment: int = 0,
    ) -> None:
        self._script = deque(script)
        self._stop = stop
        self._journal = journal
        self._polls_before_assignment = polls_before_assignment
        self._polls = 0
        self._announced = False
        self.acknowledged = 0
        self.closed = False

    def poll(self, timeout_s: float) -> Candle | None:
        self._polls += 1
        if not self._script:
            self._stop.stopped = True
            return None
        return self._script.popleft()

    def acknowledge(self) -> None:
        self.acknowledged += 1

    def has_partition_assignment(self) -> bool:
        assigned = self._polls >= self._polls_before_assignment
        if assigned and not self._announced:
            self._announced = True
            self._journal.entries.append("assigned")
        return assigned

    def close(self) -> None:
        self.closed = True


class FakeHistory(CandleHistory):
    def __init__(self, journal: Journal, candles: dict[Timeframe, list[Candle]]) -> None:
        self._journal = journal
        self._candles = candles
        self.requests: list[tuple[str, Timeframe, int]] = []

    def closed_candles(self, instrument: str, timeframe: Timeframe, limit: int) -> list[Candle]:
        self._journal.entries.append(f"history {timeframe.value}")
        self.requests.append((instrument, timeframe, limit))
        if timeframe not in self._candles:
            raise TimeframeNotServedError(f"{timeframe.value} is not served")
        return self._candles[timeframe][-limit:]


class FakePublisher(EventPublisher):
    def __init__(self) -> None:
        self.events: list[StrategyEvent] = []
        self.closed = False

    def publish(self, event: StrategyEvent) -> None:
        self.events.append(event)

    def close(self) -> None:
        self.closed = True


class RunHarness:
    """One run wired to fakes; `play` executes the loop until the script is exhausted."""

    def __init__(
        self,
        strategy: Strategy,
        script: Sequence[Candle | None],
        history: dict[Timeframe, list[Candle]],
        polls_before_assignment: int = 0,
        range_history: dict[Timeframe, list[Candle]] | None = None,
        start: datetime = FIRST_HOUR,
    ) -> None:
        self.journal = Journal()
        self.range_history = FakeRangeHistory(range_history or {})
        self.start = FixedStart(start)
        self.stop = FakeStop()
        self.source = FakeSource(script, self.stop, self.journal, polls_before_assignment)
        self.history = FakeHistory(self.journal, history)
        self.publisher = FakePublisher()
        self.readiness = FakeReadiness(self.journal)
        self.metrics = RecordingMetrics()
        self.strategy = strategy
        self.run = Run(RUN_ID, strategy.id, "EURUSD", strategy.timeframe.value, {})
        self.run.start()

    def play(self) -> None:
        RunLoop(
            self.run,
            self.strategy,
            self.source,
            WarmUp(self.history, "EURUSD", TimeRangeWarmUpRunner(self.range_history, self.start, "EURUSD")),
            self.publisher,
            self.metrics,
            self.readiness,
            self.stop,
            logging.getLogger("test"),
        ).execute()


def m5(index: int, sequence: int | None = None, close: str = "1.08050") -> Candle:
    return bar(
        "M5", FIRST_HOUR + M5_STEP * index, close=close, sequence=index + 1 if sequence is None else sequence
    )


def h1(index: int, sequence: int, open_: str = "1.0", close: str = "1.1") -> Candle:
    return bar("H1", FIRST_HOUR + H1_STEP * index, open_=open_, close=close, sequence=sequence)


def fifth_candle_run(count: int) -> RunHarness:
    harness = RunHarness(EveryFifthCandle(), [m5(i) for i in range(count)], {Timeframe.M5: []})
    harness.play()
    return harness


class TimeframeProbe(Strategy):
    """Test strategy: records each call with the closed candles seen per timeframe; marks each candle."""

    def __init__(
        self, timeframe: Timeframe, extra_timeframes: tuple[Timeframe, ...], history: dict[Timeframe, int]
    ) -> None:
        super().__init__("timeframe-probe", timeframe, extra_timeframes, history)
        self.calls: list[tuple[datetime, dict[Timeframe, list[datetime]]]] = []

    def on_candle(self, candle: Candle, context: StrategyContext) -> list[EventDraft]:
        seen = {tf: [c.open_time for c in context.closed(tf, depth)] for tf, depth in self.history.items()}
        self.calls.append((candle.open_time, seen))
        return [
            EventDraft(
                EventType.MARKER,
                candle.open_time,
                EventContent(candle.timeframe),
                EventDetails(candle.instrument, candle.timeframe),
            )
        ]


def m3(index: int, sequence: int) -> Candle:
    return bar("M3", FIRST_HOUR + M3_STEP * index, sequence=sequence)


def m15(index: int, sequence: int) -> Candle:
    return bar("M15", FIRST_HOUR + M15_STEP * index, sequence=sequence)


def m3_main_probe() -> TimeframeProbe:
    return TimeframeProbe(Timeframe.M3, (Timeframe.M15,), {Timeframe.M3: 2, Timeframe.M15: 1})


def m3_extra_probe() -> TimeframeProbe:
    return TimeframeProbe(Timeframe.M5, (Timeframe.M3,), {Timeframe.M5: 1, Timeframe.M3: 2})


# --- run loop ---


def test_ten_candles_give_two_events_with_consecutive_sequence() -> None:
    harness = fifth_candle_run(10)

    assert [(e.sequence, e.content.text) for e in harness.publisher.events] == [(1, "5"), (2, "10")]
    assert [e.event_time for e in harness.publisher.events] == [m5(4).open_time, m5(9).open_time]


def test_every_published_event_is_logged_at_info_level_with_run_and_sequence(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="test"):
        fifth_candle_run(10)

    published = [r for r in caplog.records if r.getMessage() == "event published"]
    assert [(r.levelno, r.sequence) for r in published] == [(logging.INFO, 1), (logging.INFO, 2)]  # type: ignore[attr-defined]
    assert all(r.run_id == str(RUN_ID) for r in published)  # type: ignore[attr-defined]


def test_event_ids_are_deterministic() -> None:
    first, second = fifth_candle_run(10), fifth_candle_run(10)

    assert [e.event_id for e in first.publisher.events] == [e.event_id for e in second.publisher.events]
    assert first.publisher.events[0].event_id == uuid.uuid5(RUN_ID, "1")


def test_every_published_event_is_counted() -> None:
    assert fifth_candle_run(10).metrics.events == 2


def test_every_live_candle_is_acknowledged_and_ports_are_closed() -> None:
    harness = fifth_candle_run(7)

    assert harness.source.acknowledged == 7 + 1
    assert harness.source.closed and harness.publisher.closed


def test_readiness_is_announced_once() -> None:
    assert fifth_candle_run(3).readiness.calls == 1


def test_main_and_extra_candles_are_counted_by_role() -> None:
    script = [m5(0), h1(0, 10), m5(1), m5(2), h1(1, 11)]
    harness = RunHarness(DemoMessage(), script, {Timeframe.M5: [], Timeframe.H1: []})

    harness.play()

    assert harness.metrics.candles == [
        TimeframeRole.MAIN,
        TimeframeRole.EXTRA,
        TimeframeRole.MAIN,
        TimeframeRole.MAIN,
        TimeframeRole.EXTRA,
    ]


def test_a_candle_that_was_already_applied_is_ignored_and_not_counted() -> None:
    harness = RunHarness(EveryFifthCandle(n=1), [m5(0), m5(0), m5(1)], {Timeframe.M5: []})

    harness.play()

    assert len(harness.publisher.events) == 2
    assert harness.metrics.candles == [TimeframeRole.MAIN, TimeframeRole.MAIN]


def test_a_gap_between_candles_is_normal() -> None:
    harness = RunHarness(EveryFifthCandle(n=1), [m5(0), m5(7)], {Timeframe.M5: []})

    harness.play()

    assert [e.event_time for e in harness.publisher.events] == [m5(0).open_time, m5(7).open_time]


def test_a_stop_requested_before_assignment_ends_the_run_without_warm_up() -> None:
    harness = RunHarness(EveryFifthCandle(), [], {Timeframe.M5: []}, polls_before_assignment=5)
    harness.stop.stopped = True

    harness.play()

    assert harness.history.requests == []
    assert harness.readiness.calls == 0
    assert harness.source.closed and harness.publisher.closed


# --- rewind ---


def test_an_earlier_candle_with_a_newer_sequence_fails_the_run_with_data_rewound() -> None:
    harness = RunHarness(EveryFifthCandle(n=1), [m5(10, 100), m5(0, 101)], {Timeframe.M5: []})

    with pytest.raises(DataRewoundError) as raised:
        harness.play()

    assert raised.value.exit_code is RunExitCode.DATA_REWOUND
    assert raised.value.exit_code.reason is StatusReason.DATA_REWOUND
    assert len(harness.publisher.events) == 1
    assert harness.source.closed and harness.publisher.closed


def test_a_rewind_of_an_extra_key_also_fails_the_run() -> None:
    harness = RunHarness(
        DemoMessage(), [h1(3, 20), m5(0, 21), h1(0, 22)], {Timeframe.M5: [], Timeframe.H1: []}
    )

    with pytest.raises(DataRewoundError):
        harness.play()


def test_a_rewind_after_warm_up_fails_the_run() -> None:
    harness = RunHarness(EveryFifthCandle(n=1), [m5(0, 500)], {Timeframe.M5: [m5(40, 41)]})

    with pytest.raises(DataRewoundError):
        harness.play()


# --- start-up sequence: subscribe, buffer, warm up, apply ---


def test_the_sequence_is_subscribe_buffer_warm_up_apply_then_ready() -> None:
    script = [m5(3, 4), m5(4, 5)]
    harness = RunHarness(EveryFifthCandle(n=1), script, {Timeframe.M5: [m5(2, 3)]}, polls_before_assignment=0)

    harness.play()

    assert harness.journal.entries == ["assigned", "history M5", "ready"]
    assert [e.event_time for e in harness.publisher.events] == [m5(3).open_time, m5(4).open_time]


def test_candles_that_arrive_before_the_assignment_are_buffered_and_applied_after_warm_up() -> None:
    script = [m5(5, 6), m5(6, 7), None, m5(7, 8)]
    harness = RunHarness(EveryFifthCandle(n=1), script, {Timeframe.M5: [m5(4, 5)]}, polls_before_assignment=2)

    harness.play()

    assert harness.journal.entries == ["assigned", "history M5", "ready"]
    assert [e.event_time for e in harness.publisher.events] == [
        m5(5).open_time,
        m5(6).open_time,
        m5(7).open_time,
    ]


def test_buffered_candles_the_warm_up_already_contains_are_dropped() -> None:
    script = [m5(3, 4), m5(4, 5), m5(5, 6)]
    harness = RunHarness(
        EveryFifthCandle(n=1), script, {Timeframe.M5: [m5(3, 4), m5(4, 5)]}, polls_before_assignment=3
    )

    harness.play()

    assert [e.event_time for e in harness.publisher.events] == [m5(5).open_time]


def test_warm_up_fills_the_windows_but_the_strategy_emits_nothing_about_the_past() -> None:
    history = {Timeframe.M5: [m5(i) for i in range(10)], Timeframe.H1: [h1(-2, 1), h1(-1, 2)]}
    harness = RunHarness(DemoMessage(), [], history)

    harness.play()

    assert harness.publisher.events == []
    assert harness.readiness.calls == 1


def test_warm_up_asks_every_declared_timeframe_for_its_history_depth() -> None:
    harness = RunHarness(DemoMessage(), [], {Timeframe.M5: [], Timeframe.H1: []})

    harness.play()

    assert sorted(harness.history.requests) == [("EURUSD", Timeframe.H1, 2), ("EURUSD", Timeframe.M5, 1)]


def test_demo_message_reports_the_first_hour_after_warm_up_with_the_hour_already_in_the_window() -> None:
    history = {Timeframe.M5: [m5(0, 1)], Timeframe.H1: [h1(-1, 1, "1.0", "1.1")]}
    script = [m5(1, 2), h1(0, 3, "1.1", "1.2"), m5(2, 4)]
    harness = RunHarness(DemoMessage(), script, history)

    harness.play()

    [event] = harness.publisher.events
    assert event.content.text == "H1 closed: O 1.1 H 1.08100 L 1.07900 C 1.2"
    assert event.event_time == m5(2).open_time


def test_a_timeframe_that_market_data_does_not_serve_rejects_the_start() -> None:
    harness = RunHarness(DemoMessage(), [m5(0)], {Timeframe.M5: []})

    with pytest.raises(StartRejectedError) as raised:
        harness.play()

    assert raised.value.exit_code is RunExitCode.START_REJECTED
    assert harness.readiness.calls == 0
    assert harness.publisher.events == []
    assert harness.source.closed and harness.publisher.closed


# --- a test strategy on M3, as main and as extra timeframe ---


def test_m3_as_main_timeframe_warms_up_m3_and_its_extra_with_their_depths() -> None:
    harness = RunHarness(m3_main_probe(), [], {Timeframe.M3: [m3(-1, 1)], Timeframe.M15: []})

    harness.play()

    assert sorted(harness.history.requests) == [("EURUSD", Timeframe.M15, 1), ("EURUSD", Timeframe.M3, 2)]
    assert harness.run.timeframe == "M3"
    assert harness.readiness.calls == 1


def test_m3_as_main_timeframe_calls_the_strategy_once_per_m3_candle_with_the_warm_up_in_the_window() -> None:
    strategy = m3_main_probe()
    history = {Timeframe.M3: [m3(-2, 1), m3(-1, 2)], Timeframe.M15: [m15(-1, 3)]}
    script = [m3(0, 4), m15(0, 5), m3(1, 6)]
    harness = RunHarness(strategy, script, history)

    harness.play()

    assert strategy.calls == [
        (
            m3(0, 4).open_time,
            {Timeframe.M3: [m3(-1, 2).open_time, m3(0, 4).open_time], Timeframe.M15: [m15(-1, 3).open_time]},
        ),
        (
            m3(1, 6).open_time,
            {Timeframe.M3: [m3(0, 4).open_time, m3(1, 6).open_time], Timeframe.M15: [m15(0, 5).open_time]},
        ),
    ]
    assert [(e.sequence, e.details.timeframe) for e in harness.publisher.events] == [(1, "M3"), (2, "M3")]
    assert harness.metrics.candles == [TimeframeRole.MAIN, TimeframeRole.EXTRA, TimeframeRole.MAIN]


def test_m3_as_extra_timeframe_fills_the_context_but_does_not_call_the_strategy() -> None:
    strategy = m3_extra_probe()
    history = {Timeframe.M5: [m5(-1, 1)], Timeframe.M3: [m3(-1, 2)]}
    script = [m3(0, 3), m3(1, 4), m5(0, 5)]
    harness = RunHarness(strategy, script, history)

    harness.play()

    assert sorted(harness.history.requests) == [("EURUSD", Timeframe.M3, 2), ("EURUSD", Timeframe.M5, 1)]
    assert strategy.calls == [
        (
            m5(0).open_time,
            {Timeframe.M5: [m5(0).open_time], Timeframe.M3: [m3(0, 3).open_time, m3(1, 4).open_time]},
        ),
    ]
    assert [e.details.timeframe for e in harness.publisher.events] == ["M5"]
    assert harness.metrics.candles == [TimeframeRole.EXTRA, TimeframeRole.EXTRA, TimeframeRole.MAIN]


def test_a_repeated_m3_candle_is_ignored_and_a_rewound_one_fails_the_run() -> None:
    repeated = RunHarness(
        m3_main_probe(), [m3(0, 2), m3(0, 2)], {Timeframe.M3: [m3(-1, 1)], Timeframe.M15: []}
    )
    repeated.play()
    rewound = RunHarness(m3_main_probe(), [m3(1, 3), m3(0, 4)], {Timeframe.M3: [], Timeframe.M15: []})

    assert len(repeated.publisher.events) == 1
    with pytest.raises(DataRewoundError):
        rewound.play()


def test_an_m3_strategy_whose_m3_history_is_not_served_rejects_the_start() -> None:
    harness = RunHarness(m3_main_probe(), [m3(0, 1)], {Timeframe.M15: []})

    with pytest.raises(StartRejectedError):
        harness.play()

    assert harness.publisher.events == []


def test_catalog_accepts_m3_for_a_strategy_on_m3_and_rejects_its_other_timeframes() -> None:
    catalog = StrategyCatalog({"timeframe-probe": lambda parameters: m3_main_probe()})

    catalog.require_timeframe("timeframe-probe", "M3")
    for other in ("M1", "M5", "M15"):
        with pytest.raises(TimeframeMismatchError):
            catalog.require_timeframe("timeframe-probe", other)


# --- warm-up on its own and the progress of the streams ---


def test_warm_up_reports_how_many_candles_it_read_and_seeds_the_progress() -> None:
    journal = Journal()
    history = FakeHistory(journal, {Timeframe.M5: [m5(0, 1), m5(1, 2)], Timeframe.H1: [h1(0, 3)]})
    windows, progress = CandleWindows(DemoMessage().history), StreamProgress()

    outcome = WarmUp(history, "EURUSD", unused_time_range_runner()).fill(DemoMessage(), windows, progress)

    assert outcome == WarmUpOutcome(2, ())
    assert windows.latest_closed(Timeframe.H1) == h1(0, 3)
    assert progress.admit(m5(1, 2)) is False
    assert progress.admit(m5(2, 4)) is True


def test_stream_progress_admits_a_candle_once_and_in_order() -> None:
    progress = StreamProgress()

    assert [progress.admit(m5(0, 1)), progress.admit(m5(0, 1)), progress.admit(m5(1, 2))] == [
        True,
        False,
        True,
    ]


def test_a_buffered_candle_not_later_than_the_warm_up_is_dropped_even_with_a_newer_sequence() -> None:
    progress = StreamProgress()
    progress.seed(m5(10, 20))

    assert progress.admit_buffered(m5(8, 25)) is False
    assert progress.admit_buffered(m5(10, 26)) is False
    assert progress.admit_buffered(m5(11, 27)) is True


def test_a_buffered_candle_of_a_stream_without_warm_up_is_judged_like_a_live_one() -> None:
    progress = StreamProgress()
    progress.admit_buffered(m5(10, 20))

    with pytest.raises(StreamRewoundError):
        progress.admit_buffered(m5(2, 21))


def test_stream_progress_drops_a_candle_with_an_older_sequence() -> None:
    progress = StreamProgress()
    progress.admit(m5(5, 10))

    assert progress.admit(m5(3, 8)) is False


def test_stream_progress_keeps_the_streams_apart() -> None:
    progress = StreamProgress()
    progress.admit(m5(5, 10))

    assert progress.admit(h1(0, 3)) is True


def test_stream_progress_accepts_a_gap() -> None:
    progress = StreamProgress()
    progress.admit(m5(0, 1))

    assert progress.admit(m5(50, 2)) is True


# --- catalog ---


def test_catalog_creates_known_strategy_and_rejects_unknown() -> None:
    catalog = StrategyCatalog({"every-fifth-candle": lambda parameters: EveryFifthCandle()})

    assert isinstance(catalog.create("every-fifth-candle", {}), EveryFifthCandle)
    with pytest.raises(UnknownStrategyError):
        catalog.require("nope")


def test_catalog_accepts_the_main_timeframe_of_the_strategy_and_rejects_another() -> None:
    catalog = StrategyCatalog({"every-fifth-candle": lambda parameters: EveryFifthCandle()})

    catalog.require_timeframe("every-fifth-candle", "M5")
    with pytest.raises(TimeframeMismatchError):
        catalog.require_timeframe("every-fifth-candle", "M1")
    with pytest.raises(UnknownStrategyError):
        catalog.require_timeframe("nope", "M5")


def test_exit_codes_map_to_their_reason_and_unknown_codes_to_none() -> None:
    assert RunExitCode.from_code(RunExitCode.START_REJECTED.code) is RunExitCode.START_REJECTED
    assert RunExitCode.from_code(RunExitCode.DATA_REWOUND.code) is RunExitCode.DATA_REWOUND
    assert RunExitCode.from_code(1) is None
    assert RunExitCode.from_code(None) is None


# --- candle versions (AC-I7-07, NC-I7-05) ---

M1_STEP = timedelta(minutes=1)
WARM_UP_START = FIRST_HOUR + timedelta(hours=2, minutes=30)


def m1(index: int, sequence: int, *, closed: bool = True) -> Candle:
    return bar("M1", FIRST_HOUR + M1_STEP * index, sequence=sequence, closed=closed)


def test_a_demo_strategy_is_called_on_closed_main_candles_only_when_versions_reach_the_run() -> None:
    script = [
        bar("M5", FIRST_HOUR, sequence=1, closed=False),
        bar("H1", FIRST_HOUR, sequence=2, closed=False),
        bar("M5", FIRST_HOUR, sequence=3),
        bar("M5", FIRST_HOUR + M5_STEP, sequence=4, closed=False),
    ]
    harness = RunHarness(EveryFifthCandle(n=1), script, {Timeframe.M5: []})

    harness.play()

    assert [e.event_time for e in harness.publisher.events] == [FIRST_HOUR]
    assert harness.metrics.candles == [TimeframeRole.MAIN]


def version_probe_run(script: Sequence[Candle | None]) -> tuple[RunHarness, VersionProbe]:
    probe = VersionProbe()
    range_history = {
        Timeframe.H1: [
            h1(0, 1, "1.0", "1.1"),
            bar("H1", FIRST_HOUR + H1_STEP, high="1.30000", sequence=1),
            bar("H1", FIRST_HOUR + 2 * H1_STEP, high="1.50000", sequence=1),
        ],
        Timeframe.M5: [m5(i, 1) for i in range(30)],
    }
    harness = RunHarness(probe, script, {}, range_history=range_history, start=WARM_UP_START)
    return harness, probe


def test_a_strategy_that_declares_versions_receives_every_version_of_its_timeframes_in_topic_order() -> None:
    script = [
        m1(150, 10, closed=False),
        bar("M5", WARM_UP_START, sequence=40, closed=False),
        bar("H1", FIRST_HOUR + 2 * H1_STEP, high="1.20000", sequence=20, closed=False),
        m1(150, 11),
        bar("M5", WARM_UP_START, sequence=41, closed=False),
        m1(151, 12, closed=False),
    ]
    harness, probe = version_probe_run(script)

    harness.play()

    assert probe.received == script
    assert harness.metrics.candles == [TimeframeRole.MAIN]


def test_versions_of_a_candle_are_admitted_until_its_close_then_dropped() -> None:
    script = [m1(150, 10, closed=False), m1(150, 10, closed=False), m1(150, 11), m1(150, 12, closed=False)]
    harness, probe = version_probe_run(script)

    harness.play()

    assert [c.sequence for c in probe.received] == [10, 11]


# --- time-range warm-up (lead's decision 3, MS-24, MS-26, MS-40) ---


def test_the_time_range_warm_up_serves_the_first_request_then_the_further_ones() -> None:
    harness, probe = version_probe_run([])

    harness.play()

    assert probe.analysis_start == WARM_UP_START
    assert [(r.timeframe, r.start, r.end) for r in harness.range_history.requests] == [
        (Timeframe.H1, WARM_UP_START - timedelta(days=30), WARM_UP_START),
        (Timeframe.M5, FIRST_HOUR + H1_STEP, WARM_UP_START),
    ]
    assert harness.start.asked == 1
    assert harness.history.requests == []


def test_the_time_range_warm_up_serves_only_candles_complete_by_the_start_moment() -> None:
    harness, probe = version_probe_run([])

    harness.play()

    h1_answer, m5_answer = (candles for _, candles in probe.answers)
    assert [c.open_time for c in h1_answer] == [FIRST_HOUR, FIRST_HOUR + H1_STEP]
    assert m5_answer[0].open_time == FIRST_HOUR + H1_STEP
    assert m5_answer[-1].open_time == WARM_UP_START - M5_STEP


def test_the_end_state_of_the_warm_up_is_published_first_then_the_live_events() -> None:
    script = [
        m1(150, 10, closed=False),
        bar("H1", FIRST_HOUR + 2 * H1_STEP, high="1.35000", sequence=20, closed=False),
    ]
    harness, probe = version_probe_run(script)

    harness.play()

    created, updated = harness.publisher.events
    assert (created.sequence, created.event_time, created.content.text) == (
        1,
        FIRST_HOUR + H1_STEP,
        "H1 high 1.30000",
    )
    assert (created.details.marker_id, created.details.marker_action) == (
        probe.marker_id(),
        MarkerAction.CREATE,
    )
    assert (updated.sequence, updated.event_time, updated.details.timeframe) == (
        2,
        m1(150, 1).open_time,
        "H1",
    )
    assert (updated.details.marker_id, updated.details.marker_action) == (
        probe.marker_id(),
        MarkerAction.UPDATE,
    )
    assert harness.journal.entries == ["assigned", "ready"]


def test_live_candles_not_later_than_the_warm_up_are_dropped_then_a_rewind_still_fails_the_run() -> None:
    script = [m5(27, 90), m5(29, 91), m5(30, 92), m5(31, 93), m5(3, 94)]
    harness, probe = version_probe_run(script)

    with pytest.raises(DataRewoundError):
        harness.play()

    assert [c.open_time for c in probe.received] == [m5(30).open_time, m5(31).open_time]


def test_the_time_range_warm_up_fills_the_windows_and_seeds_the_progress() -> None:
    probe = VersionProbe()
    history = FakeRangeHistory(
        {Timeframe.H1: [h1(0, 1), h1(1, 1)], Timeframe.M5: [m5(i, 1) for i in range(30)]}
    )
    windows, progress = CandleWindows(probe.history), StreamProgress()
    runner = TimeRangeWarmUpRunner(history, FixedStart(WARM_UP_START), "EURUSD")

    outcome = runner.fill(probe, probe, windows, progress)

    assert outcome.candles == 2 + 30
    assert [d.details.marker_action for d in outcome.drafts] == [MarkerAction.CREATE]
    assert [c.open_time for c in windows.closed(Timeframe.H1, 2)] == [FIRST_HOUR, FIRST_HOUR + H1_STEP]
    assert progress.admit(m5(29, 500)) is False
    assert progress.admit(m5(30, 501)) is True


class RequestingStrategy(Strategy, TimeRangeWarmUp):
    """Asks for the given ranges and nothing else; emits nothing."""

    def __init__(self, requests: list[HistoryRequest]) -> None:
        super().__init__("requesting", Timeframe.M5, (), {Timeframe.M5: 1})
        self._requests = requests

    def time_range_warm_up(self) -> TimeRangeWarmUp:
        return self

    def first_requests(self, analysis_start: datetime) -> list[HistoryRequest]:
        return self._requests

    def on_history(self, request: HistoryRequest, candles: list[Candle]) -> list[HistoryRequest]:
        return []

    def finish(self) -> list[EventDraft]:
        return []

    def on_candle(self, candle: Candle, context: StrategyContext) -> list[EventDraft]:
        return []


def run_requests(requests: list[HistoryRequest], served: dict[Timeframe, list[Candle]]) -> WarmUpOutcome:
    strategy = RequestingStrategy(requests)
    runner = TimeRangeWarmUpRunner(FakeRangeHistory(served), FixedStart(WARM_UP_START), "EURUSD")
    return runner.fill(strategy, strategy, CandleWindows(strategy.history), StreamProgress())


def test_a_request_for_an_undeclared_timeframe_fails_the_warm_up() -> None:
    with pytest.raises(WarmUpRequestError, match="H1"):
        run_requests([HistoryRequest(Timeframe.H1, FIRST_HOUR, WARM_UP_START)], {Timeframe.H1: []})


def test_a_request_beyond_the_start_moment_fails_the_warm_up() -> None:
    with pytest.raises(WarmUpRequestError, match="after the start moment"):
        run_requests([HistoryRequest(Timeframe.M5, FIRST_HOUR, WARM_UP_START + M5_STEP)], {Timeframe.M5: []})


def test_a_time_range_request_for_a_timeframe_market_data_does_not_serve_rejects_the_start() -> None:
    with pytest.raises(StartRejectedError, match="M5 is not served"):
        run_requests([HistoryRequest(Timeframe.M5, FIRST_HOUR, WARM_UP_START)], {})


def test_a_time_range_warm_up_without_data_reads_nothing_and_seeds_nothing() -> None:
    outcome = run_requests([HistoryRequest(Timeframe.M5, FIRST_HOUR, WARM_UP_START)], {Timeframe.M5: []})

    assert outcome == WarmUpOutcome(0, ())


def test_a_strategy_that_warms_up_by_counts_never_asks_for_the_start_moment() -> None:
    harness = fifth_candle_run(3)

    assert harness.start.asked == 0
    assert harness.range_history.requests == []
