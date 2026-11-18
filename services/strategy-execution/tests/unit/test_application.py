"""Unit tests of the application layer with fake ports."""

from __future__ import annotations

import logging
import uuid
from collections import deque

import pytest

from application.candle_source import CandleSource
from application.errors import UnknownStrategyError
from application.event_publisher import EventPublisher
from application.run_loop import RunLoop
from application.signals import ReadinessSignal, StopSignal
from application.strategy_catalog import StrategyCatalog
from domain.candle import Candle
from domain.every_fifth_candle import EveryFifthCandle
from domain.run import Run, StrategyEvent
from tests.fakes import RecordingMetrics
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


def run_loop(count: int) -> tuple[FakeSource, FakePublisher, FakeReadiness, RecordingMetrics]:
    stop, publisher, readiness, metrics = FakeStop(), FakePublisher(), FakeReadiness(), RecordingMetrics()
    source = FakeSource([candle(i) for i in range(count)], stop)
    run = Run(RUN_ID, "every-fifth-candle", "EURUSD", "M1", {})
    run.start()
    RunLoop(
        run, EveryFifthCandle(), source, publisher, metrics, readiness, stop, logging.getLogger("test")
    ).execute()
    return source, publisher, readiness, metrics


def test_ten_candles_give_two_events_with_consecutive_sequence() -> None:
    _, publisher, _, _ = run_loop(10)

    assert [(e.sequence, e.content.text) for e in publisher.events] == [(1, "5"), (2, "10")]
    assert [e.event_time for e in publisher.events] == [candle(4).open_time, candle(9).open_time]


def test_every_published_event_is_logged_at_info_level_with_run_and_sequence(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="test"):
        run_loop(10)

    published = [r for r in caplog.records if r.getMessage() == "event published"]
    assert [(r.levelno, r.sequence) for r in published] == [(logging.INFO, 1), (logging.INFO, 2)]  # type: ignore[attr-defined]
    assert all(r.run_id == str(RUN_ID) for r in published)  # type: ignore[attr-defined]


def test_event_ids_are_deterministic() -> None:
    _, first, _, _ = run_loop(10)
    _, second, _, _ = run_loop(10)

    assert [e.event_id for e in first.events] == [e.event_id for e in second.events]
    assert first.events[0].event_id == uuid.uuid5(RUN_ID, "1")


def test_every_published_event_is_counted() -> None:
    _, _, _, metrics = run_loop(10)

    assert metrics.events == 2


def test_every_candle_is_acknowledged_and_ports_are_closed() -> None:
    source, publisher, _, _ = run_loop(7)

    assert source.acknowledged == 7
    assert source.closed and publisher.closed


def test_readiness_is_announced_once() -> None:
    _, _, readiness, _ = run_loop(3)

    assert readiness.calls == 1


def test_catalog_creates_known_strategy_and_rejects_unknown() -> None:
    catalog = StrategyCatalog({"every-fifth-candle": lambda parameters: EveryFifthCandle()})

    assert isinstance(catalog.create("every-fifth-candle", {}), EveryFifthCandle)
    with pytest.raises(UnknownStrategyError):
        catalog.require("nope")
