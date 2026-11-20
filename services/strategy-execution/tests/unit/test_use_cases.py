"""Unit tests of the command use cases, the monitor and the shutdown, with fake ports."""

from __future__ import annotations

import logging
import uuid

import pytest

from application.commands import CommandResult, CommandType, StartRunCommand, StopRunCommand
from application.run_exit_code import RunExitCode
from application.run_launcher import RunStatus
from application.run_monitor import RunMonitor
from application.run_registry import RunRegistry
from application.start_run import StartRun
from application.stop_all_runs import StopAllRuns
from application.stop_run import StopRun
from application.strategy_catalog import StrategyCatalog
from domain.every_fifth_candle import EveryFifthCandle
from domain.run_record import RunPhase
from domain.run_status import ReportedState, RunStatusReport, StatusReason
from tests.fakes import FakeLauncher, RecordingMetrics, RecordingReporter

RUN_ID = uuid.UUID("6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11")
OTHER_RUN_ID = uuid.UUID("7a1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c22")
START_ID = uuid.UUID("a3e4c1d2-7b8f-4e9a-9c0d-1e2f3a4b5c6d")
SECOND_START_ID = uuid.UUID("a3e4c1d2-7b8f-4e9a-9c0d-1e2f3a4b5c7e")
STOP_ID = uuid.UUID("b4f5d2e3-8c9a-4fab-8d1e-2f3a4b5c6d7e")
SECOND_STOP_ID = uuid.UUID("b4f5d2e3-8c9a-4fab-8d1e-2f3a4b5c6d8f")
LOGGER = logging.getLogger("test")


def start_command(
    command_id: uuid.UUID = START_ID,
    run_id: uuid.UUID = RUN_ID,
    strategy_id: str = "every-fifth-candle",
    mode: str = "live",
) -> StartRunCommand:
    return StartRunCommand(command_id, run_id, strategy_id, "EURUSD", "M5", mode)


class Executor:
    """The use cases wired to fakes, as the supervisor wires them to adapters."""

    def __init__(self, capacity: int = 1) -> None:
        self.registry = RunRegistry()
        self.launcher = FakeLauncher(capacity)
        self.reporter = RecordingReporter()
        self.metrics = RecordingMetrics()
        catalog = StrategyCatalog({"every-fifth-candle": lambda parameters: EveryFifthCandle()})
        self.start = StartRun(self.registry, self.launcher, catalog, self.reporter, self.metrics, LOGGER)
        self.stop = StopRun(self.registry, self.launcher, self.reporter, self.metrics, 1.0)
        self.stop_all = StopAllRuns(self.registry, self.launcher, self.reporter, 1.0, LOGGER)
        self.monitor = RunMonitor(self.registry, self.launcher, self.reporter, LOGGER)

    def start_consuming(self, run_id: uuid.UUID = RUN_ID) -> None:
        self.launcher.set_status(run_id, RunStatus.CONSUMING)
        self.monitor.check()


def test_start_launches_the_run_and_waits_for_consumption_before_reporting() -> None:
    executor = Executor()

    executor.start.execute(start_command())

    assert executor.launcher.launched == [RUN_ID]
    assert executor.reporter.reports == []
    assert executor.metrics.commands == [(CommandType.RUN_START, CommandResult.STARTED)]


def test_running_is_reported_once_the_process_consumes_and_answers_the_start_command() -> None:
    executor = Executor()
    executor.start.execute(start_command())

    executor.start_consuming()
    executor.monitor.check()

    assert executor.reporter.reports == [RunStatusReport(RUN_ID, ReportedState.RUNNING, None, START_ID)]


def test_repeated_start_command_has_no_effect_and_is_answered_with_the_current_status() -> None:
    executor = Executor()
    executor.start.execute(start_command())
    executor.start_consuming()

    executor.start.execute(start_command())

    assert executor.launcher.launched == [RUN_ID]
    assert executor.reporter.reports[-1] == RunStatusReport(RUN_ID, ReportedState.RUNNING, None, START_ID)
    assert executor.metrics.commands[-1] == (CommandType.RUN_START, CommandResult.DUPLICATE)


def test_start_of_a_run_that_already_runs_under_a_new_command_is_answered_running() -> None:
    executor = Executor()
    executor.start.execute(start_command())
    executor.start_consuming()

    executor.start.execute(start_command(SECOND_START_ID))

    assert executor.launcher.launched == [RUN_ID]
    assert executor.reporter.reports[-1] == RunStatusReport(
        RUN_ID, ReportedState.RUNNING, None, SECOND_START_ID
    )


def test_repeated_start_while_the_process_is_still_starting_sends_nothing_yet() -> None:
    executor = Executor()
    executor.start.execute(start_command())

    executor.start.execute(start_command())

    assert executor.reporter.reports == []
    assert executor.launcher.launched == [RUN_ID]


def test_unknown_strategy_is_answered_failed_start_rejected() -> None:
    executor = Executor()

    executor.start.execute(start_command(strategy_id="nope"))

    [report] = executor.reporter.reports
    assert (report.state, report.reason, report.command_id) == (
        ReportedState.FAILED,
        StatusReason.START_REJECTED,
        START_ID,
    )
    assert report.detail is not None and "nope" in report.detail
    assert executor.launcher.launched == []
    assert executor.metrics.commands == [(CommandType.RUN_START, CommandResult.REJECTED)]


def test_historical_mode_is_rejected() -> None:
    executor = Executor()

    executor.start.execute(start_command(mode="historical"))

    assert executor.reporter.reports[0].reason is StatusReason.START_REJECTED
    assert executor.launcher.launched == []


def test_second_run_beyond_the_capacity_is_rejected_and_the_first_keeps_running() -> None:
    executor = Executor(capacity=1)
    executor.start.execute(start_command())
    executor.start_consuming()

    executor.start.execute(start_command(SECOND_START_ID, OTHER_RUN_ID))

    rejection = executor.reporter.reports[-1]
    assert (rejection.run_id, rejection.state, rejection.reason) == (
        OTHER_RUN_ID,
        ReportedState.FAILED,
        StatusReason.START_REJECTED,
    )
    assert executor.launcher.launched == [RUN_ID]
    record = executor.registry.find(RUN_ID)
    assert record is not None and record.phase is RunPhase.RUNNING


def test_repeated_rejected_start_is_answered_with_the_same_failure() -> None:
    executor = Executor()
    executor.start.execute(start_command(strategy_id="nope"))

    executor.start.execute(start_command(strategy_id="nope"))

    first, second = executor.reporter.reports
    assert first == second
    assert executor.metrics.commands[-1] == (CommandType.RUN_START, CommandResult.DUPLICATE)


def test_stop_stops_the_process_and_reports_stopped_user_request() -> None:
    executor = Executor()
    executor.start.execute(start_command())
    executor.start_consuming()

    executor.stop.execute(StopRunCommand(STOP_ID, RUN_ID))

    assert executor.launcher.stopped == [RUN_ID]
    assert executor.reporter.reports[-1] == RunStatusReport(
        RUN_ID, ReportedState.STOPPED, StatusReason.USER_REQUEST, STOP_ID
    )
    assert executor.registry.live_count() == 0
    assert executor.metrics.commands[-1] == (CommandType.RUN_STOP, CommandResult.STOPPED)


def test_stop_while_the_run_is_still_starting_stops_it() -> None:
    executor = Executor()
    executor.start.execute(start_command())

    executor.stop.execute(StopRunCommand(STOP_ID, RUN_ID))

    assert executor.launcher.stopped == [RUN_ID]
    assert executor.reporter.reports[-1].state is ReportedState.STOPPED


def test_repeated_stop_command_is_answered_stopped_without_stopping_again() -> None:
    executor = Executor()
    executor.start.execute(start_command())
    executor.start_consuming()
    executor.stop.execute(StopRunCommand(STOP_ID, RUN_ID))

    executor.stop.execute(StopRunCommand(STOP_ID, RUN_ID))
    executor.stop.execute(StopRunCommand(SECOND_STOP_ID, RUN_ID))

    assert executor.launcher.stopped == [RUN_ID]
    assert [r.state for r in executor.reporter.reports[1:]] == [ReportedState.STOPPED] * 3
    assert executor.reporter.reports[-1].command_id == SECOND_STOP_ID


def test_stop_of_a_run_the_executor_does_not_hold_is_answered_stopped() -> None:
    executor = Executor()

    executor.stop.execute(StopRunCommand(STOP_ID, RUN_ID))

    assert executor.reporter.reports == [
        RunStatusReport(RUN_ID, ReportedState.STOPPED, StatusReason.USER_REQUEST, STOP_ID)
    ]
    assert executor.launcher.stopped == []
    assert executor.metrics.commands == [(CommandType.RUN_STOP, CommandResult.NOT_HELD)]


def test_repeated_stop_of_an_unknown_run_counts_as_duplicate() -> None:
    executor = Executor()
    executor.stop.execute(StopRunCommand(STOP_ID, RUN_ID))

    executor.stop.execute(StopRunCommand(STOP_ID, RUN_ID))

    assert executor.metrics.commands[-1] == (CommandType.RUN_STOP, CommandResult.DUPLICATE)
    assert len(executor.reporter.reports) == 2


def test_stop_of_a_failed_run_is_answered_with_the_failure() -> None:
    executor = Executor()
    executor.start.execute(start_command())
    executor.launcher.set_status(RUN_ID, RunStatus.EXITED, 1)
    executor.monitor.check()

    executor.stop.execute(StopRunCommand(STOP_ID, RUN_ID))

    last = executor.reporter.reports[-1]
    assert (last.state, last.reason, last.command_id) == (
        ReportedState.FAILED,
        StatusReason.PROCESS_EXITED,
        STOP_ID,
    )


def test_process_exit_without_a_stop_command_is_reported_failed_once_and_frees_the_capacity() -> None:
    executor = Executor()
    executor.start.execute(start_command())
    executor.start_consuming()
    executor.launcher.set_status(RUN_ID, RunStatus.EXITED, -9)

    executor.monitor.check()
    executor.monitor.check()

    [running, failed] = executor.reporter.reports
    assert running.state is ReportedState.RUNNING
    assert (failed.state, failed.reason, failed.command_id) == (
        ReportedState.FAILED,
        StatusReason.PROCESS_EXITED,
        None,
    )
    assert failed.detail is not None and "-9" in failed.detail
    assert executor.launcher.released == [RUN_ID]
    assert executor.registry.live_count() == 0


def test_a_process_that_exits_before_consuming_is_reported_failed() -> None:
    executor = Executor()
    executor.start.execute(start_command())
    executor.launcher.set_status(RUN_ID, RunStatus.EXITED, 1)

    executor.monitor.check()

    assert [r.reason for r in executor.reporter.reports] == [StatusReason.PROCESS_EXITED]


def test_a_new_run_can_start_after_the_previous_one_stopped() -> None:
    executor = Executor(capacity=1)
    executor.start.execute(start_command())
    executor.stop.execute(StopRunCommand(STOP_ID, RUN_ID))

    executor.start.execute(start_command(SECOND_START_ID, OTHER_RUN_ID))

    assert executor.launcher.launched == [RUN_ID, OTHER_RUN_ID]


def test_shutdown_stops_every_live_run_and_reports_shutdown() -> None:
    executor = Executor(capacity=2)
    executor.start.execute(start_command())
    executor.start.execute(start_command(SECOND_START_ID, OTHER_RUN_ID))
    executor.start_consuming()

    executor.stop_all.execute()

    assert sorted(executor.launcher.stopped) == sorted([RUN_ID, OTHER_RUN_ID])
    reports = [r for r in executor.reporter.reports if r.state is ReportedState.STOPPED]
    assert {(r.run_id, r.reason, r.command_id) for r in reports} == {
        (RUN_ID, StatusReason.SHUTDOWN, None),
        (OTHER_RUN_ID, StatusReason.SHUTDOWN, None),
    }
    assert executor.registry.live_count() == 0


def test_shutdown_without_runs_reports_nothing() -> None:
    executor = Executor()

    executor.stop_all.execute()

    assert executor.reporter.reports == []


def test_shutdown_stops_all_processes_even_when_reporting_fails() -> None:
    executor = Executor(capacity=2)
    executor.start.execute(start_command())
    executor.start.execute(start_command(SECOND_START_ID, OTHER_RUN_ID))

    class Broken(RecordingReporter):
        def report(self, status: RunStatusReport) -> None:
            raise OSError("broker gone")

    executor.stop_all = StopAllRuns(executor.registry, executor.launcher, Broken(), 1.0, LOGGER)
    with pytest.raises(OSError):
        executor.stop_all.execute()

    assert len(executor.launcher.stopped) == 2


def test_start_with_a_timeframe_other_than_the_strategy_main_timeframe_is_rejected() -> None:
    executor = Executor()

    executor.start.execute(StartRunCommand(START_ID, RUN_ID, "every-fifth-candle", "EURUSD", "M1", "live"))

    [report] = executor.reporter.reports
    assert (report.state, report.reason, report.command_id) == (
        ReportedState.FAILED,
        StatusReason.START_REJECTED,
        START_ID,
    )
    assert report.detail is not None and "M5" in report.detail
    assert executor.launcher.launched == []


def test_a_run_that_rejects_its_own_start_is_reported_start_rejected_for_the_start_command() -> None:
    executor = Executor()
    executor.start.execute(start_command())
    executor.launcher.set_status(RUN_ID, RunStatus.EXITED, RunExitCode.START_REJECTED.code)

    executor.monitor.check()

    [failed] = executor.reporter.reports
    assert (failed.state, failed.reason, failed.command_id) == (
        ReportedState.FAILED,
        StatusReason.START_REJECTED,
        START_ID,
    )
    assert failed.detail is not None and executor.launcher.released == [RUN_ID]


def test_a_run_that_found_its_stream_rewound_is_reported_failed_data_rewound() -> None:
    executor = Executor()
    executor.start.execute(start_command())
    executor.start_consuming()
    executor.launcher.set_status(RUN_ID, RunStatus.EXITED, RunExitCode.DATA_REWOUND.code)

    executor.monitor.check()

    [running, failed] = executor.reporter.reports
    assert running.state is ReportedState.RUNNING
    assert (failed.state, failed.reason, failed.command_id) == (
        ReportedState.FAILED,
        StatusReason.DATA_REWOUND,
        None,
    )
    assert failed.detail is not None
    assert executor.registry.live_count() == 0
