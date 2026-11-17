"""Use case: `run.stop`."""

from __future__ import annotations

from application.command_metrics import CommandMetrics
from application.commands import CommandResult, CommandType, StopRunCommand
from application.run_launcher import RunLauncher
from application.run_registry import RunRegistry
from application.status_reporter import StatusReporter
from domain.run_status import ReportedState, RunStatusReport, StatusReason


class StopRun:
    """Stops the run process gracefully, or answers a repeated or unknown stop with the current status."""

    def __init__(
        self,
        registry: RunRegistry,
        launcher: RunLauncher,
        reporter: StatusReporter,
        metrics: CommandMetrics,
        stop_timeout_s: float,
    ) -> None:
        """Receive the collaborators and the time a run gets to stop."""
        self._registry = registry
        self._launcher = launcher
        self._reporter = reporter
        self._metrics = metrics
        self._stop_timeout_s = stop_timeout_s

    def execute(self, command: StopRunCommand) -> None:
        """Stop the run and report `stopped` with reason `user_request`."""
        repeated = self._registry.was_handled(command.command_id)
        record = self._registry.find(command.run_id)
        self._registry.remember_command(command.command_id, command.run_id)
        if record is None:
            self._reporter.report(
                RunStatusReport(
                    command.run_id, ReportedState.STOPPED, StatusReason.USER_REQUEST, command.command_id
                )
            )
            self._metrics.command_handled(
                CommandType.RUN_STOP, CommandResult.DUPLICATE if repeated else CommandResult.NOT_HELD
            )
            return
        if not record.is_live:
            self._answer_again(record.current_status(command.command_id))
            return
        self._launcher.stop(command.run_id, self._stop_timeout_s)
        self._reporter.report(record.stop(StatusReason.USER_REQUEST, command.command_id))
        self._metrics.command_handled(CommandType.RUN_STOP, CommandResult.STOPPED)

    def _answer_again(self, status: RunStatusReport | None) -> None:
        if status is not None:
            self._reporter.report(status)
        self._metrics.command_handled(CommandType.RUN_STOP, CommandResult.DUPLICATE)
