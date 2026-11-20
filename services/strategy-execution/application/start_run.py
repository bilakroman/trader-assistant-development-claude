"""Use case: `run.start`."""

from __future__ import annotations

import logging

from application.command_metrics import CommandMetrics
from application.commands import CommandResult, CommandType, StartRunCommand
from application.errors import (
    CapacityReachedError,
    RunLaunchError,
    TimeframeMismatchError,
    UnknownStrategyError,
    UnsupportedModeError,
)
from application.run_launcher import RunLauncher
from application.run_registry import RunRegistry
from application.status_reporter import StatusReporter
from application.strategy_catalog import StrategyCatalog
from domain.run import Run
from domain.run_record import RunRecord
from domain.run_status import ReportedState, RunStatusReport, StatusReason

LIVE_MODE = "live"
MAX_DETAIL_LENGTH = 500


class StartRun:
    """Starts the run process, or answers a repeated command from what is already known."""

    def __init__(
        self,
        registry: RunRegistry,
        launcher: RunLauncher,
        catalog: StrategyCatalog,
        reporter: StatusReporter,
        metrics: CommandMetrics,
        logger: logging.Logger,
    ) -> None:
        """Receive the collaborators."""
        self._registry = registry
        self._launcher = launcher
        self._catalog = catalog
        self._reporter = reporter
        self._metrics = metrics
        self._logger = logger

    def execute(self, command: StartRunCommand) -> None:
        """Start the run; `running` is reported later by `RunMonitor`, once the process consumes."""
        existing = self._registry.find(command.run_id)
        self._registry.remember_command(command.command_id, command.run_id)
        if existing is None:
            self._start(command)
            return
        self._answer_again(existing, command)

    def _answer_again(self, record: RunRecord, command: StartRunCommand) -> None:
        status = record.current_status(command.command_id)
        if status is not None:
            self._reporter.report(status)
        self._metrics.command_handled(CommandType.RUN_START, CommandResult.DUPLICATE)

    def _start(self, command: StartRunCommand) -> None:
        run = Run(command.run_id, command.strategy_id, command.instrument, command.timeframe, {})
        try:
            self._ensure_supported(command)
            self._launcher.launch(run)
        except (
            UnknownStrategyError,
            TimeframeMismatchError,
            CapacityReachedError,
            RunLaunchError,
            UnsupportedModeError,
        ) as error:
            self._reject(run, command, str(error)[:MAX_DETAIL_LENGTH])
            return
        self._registry.add(RunRecord(run, command.command_id))
        self._metrics.command_handled(CommandType.RUN_START, CommandResult.STARTED)
        self._logger.info("run launched", extra={"run_id": str(run.run_id)})

    def _ensure_supported(self, command: StartRunCommand) -> None:
        self._catalog.require_timeframe(command.strategy_id, command.timeframe)
        if command.mode != LIVE_MODE:
            raise UnsupportedModeError(f"mode {command.mode!r} is not supported")

    def _reject(self, run: Run, command: StartRunCommand, detail: str) -> None:
        record = RunRecord.rejected(run, command.command_id, detail)
        self._registry.add(record)
        self._logger.warning("start rejected: %s", detail, extra={"run_id": str(run.run_id)})
        self._reporter.report(
            RunStatusReport(
                run.run_id, ReportedState.FAILED, StatusReason.START_REJECTED, command.command_id, detail
            )
        )
        self._metrics.command_handled(CommandType.RUN_START, CommandResult.REJECTED)
