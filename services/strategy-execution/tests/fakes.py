"""Test doubles of the application ports."""

from __future__ import annotations

import uuid

from application.candle_metrics import TimeframeRole
from application.command_metrics import CommandMetrics
from application.commands import CommandResult, CommandType
from application.errors import CapacityReachedError
from application.run_launcher import RunLauncher, RunReport, RunStatus
from application.run_metrics import RunMetrics
from application.status_reporter import StatusReporter
from domain.run import Run
from domain.run_status import RunStatusReport


class FakeLauncher(RunLauncher):
    """Launches nothing; tests set the status each run reports."""

    def __init__(self, capacity: int = 1) -> None:
        self.capacity = capacity
        self.launched: list[uuid.UUID] = []
        self.stopped: list[uuid.UUID] = []
        self.released: list[uuid.UUID] = []
        self.statuses: dict[uuid.UUID, RunReport] = {}

    def launch(self, run: Run) -> None:
        if len(self.statuses) >= self.capacity:
            raise CapacityReachedError(f"capacity of {self.capacity} live run(s) reached")
        self.launched.append(run.run_id)
        self.statuses[run.run_id] = RunReport(RunStatus.STARTING)

    def report(self, run_id: uuid.UUID) -> RunReport:
        return self.statuses.get(run_id, RunReport(RunStatus.NOT_LAUNCHED))

    def stop(self, run_id: uuid.UUID, timeout_s: float) -> None:
        self.stopped.append(run_id)
        self.statuses.pop(run_id, None)

    def release(self, run_id: uuid.UUID) -> None:
        self.released.append(run_id)
        self.statuses.pop(run_id, None)

    def set_status(self, run_id: uuid.UUID, status: RunStatus, exit_code: int | None = None) -> None:
        self.statuses[run_id] = RunReport(status, exit_code)


class RecordingReporter(StatusReporter):
    def __init__(self) -> None:
        self.reports: list[RunStatusReport] = []
        self.started_announcements = 0

    def report(self, status: RunStatusReport) -> None:
        self.reports.append(status)

    def announce_started(self) -> None:
        self.started_announcements += 1


class RecordingMetrics(CommandMetrics, RunMetrics):
    def __init__(self) -> None:
        self.commands: list[tuple[CommandType, CommandResult]] = []
        self.events = 0
        self.candles: list[TimeframeRole] = []

    def command_handled(self, command_type: CommandType, result: CommandResult) -> None:
        self.commands.append((command_type, result))

    def event_published(self) -> None:
        self.events += 1

    def candle_processed(self, role: TimeframeRole) -> None:
        self.candles.append(role)
