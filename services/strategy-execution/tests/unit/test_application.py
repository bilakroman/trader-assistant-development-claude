"""Unit tests of the application layer with fake ports."""

from __future__ import annotations

import logging
import uuid
from collections import deque

import pytest

from application.candle_source import CandleSource
from application.errors import UnknownStrategyError
from application.event_publisher import EventPublisher
from application.run_launcher import RunLauncher, RunReport, RunStatus
from application.run_loop import RunLoop
from application.run_supervisor import RunSupervisor
from application.signals import ReadinessSignal, StopSignal
from application.strategy_catalog import StrategyCatalog
from domain.candle import Candle
from domain.every_fifth_candle import EveryFifthCandle
from domain.run import Run, RunState, StrategyEvent
from tests.support import candle

RUN_ID = uuid.UUID("3fa85f64-5717-4562-b3fc-2c963f66afa6")


class FakeStop(StopSignal):
    def __init__(self) -> None:
        self.stopped = False

    def is_set(self) -> bool:
        return self.stopped


class FakeReadiness(ReadinessSignal):
    def __init__(self) -> None:
        self.calls = 0

    def mark_ready(self) -> None:
        self.calls += 1


class FakeSource(CandleSource):
    """Hands out its candles, then stops the run on the next poll."""

    def __init__(self, candles: list[Candle], stop: FakeStop) -> None:
        self._candles = deque(candles)
        self._stop = stop
        self.acknowledged = 0
        self.closed = False

    def poll(self, timeout_s: float) -> Candle | None:
        if not self._candles:
            self._stop.stopped = True
            return None
        return self._candles.popleft()

    def acknowledge(self) -> None:
        self.acknowledged += 1

    def has_partition_assignment(self) -> bool:
        return True

    def close(self) -> None:
        self.closed = True


class FakePublisher(EventPublisher):
    def __init__(self) -> None:
        self.events: list[StrategyEvent] = []
        self.closed = False

    def publish(self, event: StrategyEvent) -> None:
        self.events.append(event)

    def close(self) -> None:
        self.closed = True


def run_loop(count: int) -> tuple[FakeSource, FakePublisher, FakeReadiness]:
    stop, publisher, readiness = FakeStop(), FakePublisher(), FakeReadiness()
    source = FakeSource([candle(i) for i in range(count)], stop)
    run = Run(RUN_ID, "every-fifth-candle", "EURUSD", "M1", {})
    run.start()
    RunLoop(run, EveryFifthCandle(), source, publisher, readiness, stop, logging.getLogger("test")).execute()
    return source, publisher, readiness


def test_ten_candles_give_two_events_with_consecutive_sequence() -> None:
    _, publisher, _ = run_loop(10)

    assert [(e.sequence, e.content.text) for e in publisher.events] == [(1, "5"), (2, "10")]
    assert [e.event_time for e in publisher.events] == [candle(4).open_time, candle(9).open_time]


def test_event_ids_are_deterministic() -> None:
    _, first, _ = run_loop(10)
    _, second, _ = run_loop(10)

    assert [e.event_id for e in first.events] == [e.event_id for e in second.events]
    assert first.events[0].event_id == uuid.uuid5(RUN_ID, "1")


def test_every_candle_is_acknowledged_and_ports_are_closed() -> None:
    source, publisher, _ = run_loop(7)

    assert source.acknowledged == 7
    assert source.closed and publisher.closed


def test_readiness_is_announced_once() -> None:
    _, _, readiness = run_loop(3)

    assert readiness.calls == 1


class FakeLauncher(RunLauncher):
    def __init__(self, status: RunStatus, exit_code: int | None = None) -> None:
        self.current = RunReport(status, exit_code)
        self.launched = 0
        self.stopped = 0

    def launch(self, run: Run) -> None:
        self.launched += 1

    def report(self) -> RunReport:
        return self.current

    def stop(self, timeout_s: float) -> None:
        self.stopped += 1


def supervisor(launcher: FakeLauncher) -> tuple[RunSupervisor, Run]:
    run = Run(RUN_ID, "every-fifth-candle", "EURUSD", "M1", {})
    return RunSupervisor(run, launcher, logging.getLogger("test")), run


def test_supervisor_is_ready_only_while_consuming() -> None:
    launcher = FakeLauncher(RunStatus.STARTING)
    sut, _ = supervisor(launcher)
    sut.start()

    assert sut.is_ready() is False
    launcher.current = RunReport(RunStatus.CONSUMING)
    assert sut.is_ready() is True


def test_crashed_run_is_logged_once_reported_not_ready_and_not_restarted(
    caplog: pytest.LogCaptureFixture,
) -> None:
    launcher = FakeLauncher(RunStatus.CONSUMING)
    sut, run = supervisor(launcher)
    sut.start()
    launcher.current = RunReport(RunStatus.EXITED, -9)

    with caplog.at_level(logging.ERROR):
        sut.check()
        sut.check()

    assert [r.levelno for r in caplog.records] == [logging.ERROR]
    assert run.state is RunState.FAILED
    assert sut.is_ready() is False
    assert launcher.launched == 1


def test_stop_stops_run_and_launcher() -> None:
    launcher = FakeLauncher(RunStatus.CONSUMING)
    sut, run = supervisor(launcher)
    sut.start()

    sut.stop(1.0)

    assert run.state is RunState.STOPPED and launcher.stopped == 1


def test_failed_launch_marks_run_failed() -> None:
    class Failing(FakeLauncher):
        def launch(self, run: Run) -> None:
            raise OSError("no process")

    sut, run = supervisor(Failing(RunStatus.NOT_LAUNCHED))

    with pytest.raises(OSError):
        sut.start()
    assert run.state is RunState.FAILED


def test_catalog_creates_known_strategy_and_rejects_unknown() -> None:
    catalog = StrategyCatalog({"every-fifth-candle": lambda parameters: EveryFifthCandle()})

    assert isinstance(catalog.create("every-fifth-candle", {}), EveryFifthCandle)
    with pytest.raises(UnknownStrategyError):
        catalog.require("nope")
