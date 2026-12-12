"""Unit tests of the process launcher (real child processes), the metrics and the Kafka probe."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime

import pytest
from confluent_kafka import KafkaError, KafkaException

from adapters.kafka_reachability_probe import RESULT_VALIDITY, KafkaReachabilityProbe
from adapters.process_run_launcher import ProcessRunLauncher
from adapters.prometheus_metrics import PrometheusMetrics
from application.candle_metrics import TimeframeRole
from application.clock import Clock
from application.commands import CommandResult, CommandType
from application.errors import CapacityReachedError
from application.readiness import AllReady, ReadinessCheck
from application.run_launcher import RunStatus
from application.run_metrics import RunMetrics
from application.run_worker import RunWorker
from application.signals import ReadinessSignal, StopSignal
from domain.run import Run
from domain.timeframe import Timeframe
from domain.version_incident import VersionIncidentKind

WAIT_S = 20.0
RUN_ID = uuid.UUID("6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11")
OTHER_RUN_ID = uuid.UUID("7a1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c22")


class WaitingWorker(RunWorker):
    """Announces readiness, counts one event and runs until asked to stop."""

    def execute(self, run: Run, stop: StopSignal, readiness: ReadinessSignal, metrics: RunMetrics) -> None:
        readiness.mark_ready()
        metrics.event_published()
        metrics.version_incident(VersionIncidentKind.LATE, Timeframe.M5)
        while not stop.is_set():
            time.sleep(0.05)


class FailingWorker(RunWorker):
    def execute(self, run: Run, stop: StopSignal, readiness: ReadinessSignal, metrics: RunMetrics) -> None:
        raise SystemExit(3)


class IgnoringWorker(RunWorker):
    """Never looks at the stop signal: has to be terminated."""

    def execute(self, run: Run, stop: StopSignal, readiness: ReadinessSignal, metrics: RunMetrics) -> None:
        readiness.mark_ready()
        time.sleep(60)


def new_run(run_id: uuid.UUID = RUN_ID) -> Run:
    return Run(run_id, "every-fifth-candle", "EURUSD", "M5", {})


def wait_for(launcher: ProcessRunLauncher, run_id: uuid.UUID, status: RunStatus) -> None:
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        if launcher.report(run_id).status is status:
            return
        time.sleep(0.1)
    raise AssertionError(f"run did not reach {status}: {launcher.report(run_id)}")


def test_launched_run_becomes_consuming_counts_events_and_stops_gracefully() -> None:
    launcher = ProcessRunLauncher(WaitingWorker(), 1)
    launcher.launch(new_run())

    wait_for(launcher, RUN_ID, RunStatus.CONSUMING)
    launcher.stop(RUN_ID, 10.0)

    assert launcher.counters.events_total() == 1
    assert launcher.counters.version_incidents_total(VersionIncidentKind.LATE, Timeframe.M5) == 1
    assert launcher.counters.version_incidents_total(VersionIncidentKind.LATE, Timeframe.M3) == 0
    assert launcher.report(RUN_ID).status is RunStatus.NOT_LAUNCHED


def test_capacity_is_enforced_and_freed_by_stop() -> None:
    launcher = ProcessRunLauncher(WaitingWorker(), 1)
    launcher.launch(new_run())

    with pytest.raises(CapacityReachedError):
        launcher.launch(new_run(OTHER_RUN_ID))

    launcher.stop(RUN_ID, 10.0)
    launcher.launch(new_run(OTHER_RUN_ID))
    launcher.stop(OTHER_RUN_ID, 10.0)


def test_exited_process_is_reported_with_its_exit_code_and_released() -> None:
    launcher = ProcessRunLauncher(FailingWorker(), 1)
    launcher.launch(new_run())

    wait_for(launcher, RUN_ID, RunStatus.EXITED)

    assert launcher.report(RUN_ID).exit_code == 3
    launcher.release(RUN_ID)
    assert launcher.report(RUN_ID).status is RunStatus.NOT_LAUNCHED
    launcher.launch(new_run())
    launcher.release(RUN_ID)


def test_a_run_that_ignores_the_stop_signal_is_terminated() -> None:
    launcher = ProcessRunLauncher(IgnoringWorker(), 1)
    launcher.launch(new_run())
    wait_for(launcher, RUN_ID, RunStatus.CONSUMING)

    started = time.monotonic()
    launcher.stop(RUN_ID, 0.5)

    assert time.monotonic() - started < 10.0
    assert launcher.report(RUN_ID).status is RunStatus.NOT_LAUNCHED


def test_stopping_an_unknown_run_does_nothing() -> None:
    ProcessRunLauncher(WaitingWorker(), 1).stop(RUN_ID, 1.0)


def test_metrics_page_has_the_design_metrics_and_the_runtime_defaults() -> None:
    incidents = {
        (VersionIncidentKind.MISSED, Timeframe.M5): 2,
        (VersionIncidentKind.LATE, Timeframe.M3): 4,
        (VersionIncidentKind.RECOVERED, Timeframe.H1): 6,
    }
    metrics = PrometheusMetrics(
        lambda: 1,
        lambda: 7,
        lambda role: 3 if role is TimeframeRole.MAIN else 5,
        lambda kind, timeframe: incidents.get((kind, timeframe), 0),
    )
    metrics.command_handled(CommandType.RUN_START, CommandResult.STARTED)
    metrics.request_served("GET", "/metrics", 200, 0.01)

    page = metrics.render().decode()

    assert "runs_active 1.0" in page
    assert "strategy_events_published_total 7.0" in page
    assert 'run_candles_processed_total{timeframe_role="main"} 3.0' in page
    assert 'run_candles_processed_total{timeframe_role="extra"} 5.0' in page
    assert 'market_structure_missed_versions_total{timeframe="M5"} 2.0' in page
    assert 'market_structure_late_versions_total{timeframe="M3"} 4.0' in page
    assert 'market_structure_recoveries_total{timeframe="H1"} 6.0' in page
    assert 'market_structure_recoveries_total{timeframe="M5"} 0.0' in page
    assert 'run_commands_total{result="started",type="run.start"} 1.0' in page
    assert 'http_requests_total{method="GET",route="/metrics",status="200"} 1.0' in page
    assert "http_request_duration_seconds_bucket" in page
    assert "python_gc_objects_collected_total" in page
    assert "process_resident_memory_bytes" in page


class SteppingClock(Clock):
    def __init__(self) -> None:
        self.current = datetime(2026, 1, 1, tzinfo=UTC)

    def now(self) -> datetime:
        return self.current


class FakeAdmin:
    def __init__(self) -> None:
        self.reachable = True
        self.calls = 0

    def list_topics(self, *, timeout: float) -> object:
        self.calls += 1
        if not self.reachable:
            raise KafkaException(KafkaError(KafkaError._TRANSPORT))
        return object()


def test_probe_follows_the_broker_and_caches_the_answer_for_a_short_time() -> None:
    admin, clock = FakeAdmin(), SteppingClock()
    probe = KafkaReachabilityProbe(admin, clock)

    assert probe.is_ready() is True
    admin.reachable = False
    assert probe.is_ready() is True
    assert admin.calls == 1

    clock.current += RESULT_VALIDITY
    assert probe.is_ready() is False
    assert admin.calls == 2


class Flag(ReadinessCheck):
    def __init__(self, ready: bool) -> None:
        self._ready = ready

    def is_ready(self) -> bool:
        return self._ready


def test_all_ready_needs_every_check() -> None:
    assert AllReady([Flag(True), Flag(True)]).is_ready() is True
    assert AllReady([Flag(True), Flag(False)]).is_ready() is False
    assert AllReady([]).is_ready() is True
