"""Use case: SIGTERM, stop every live run and report it."""

from __future__ import annotations

import logging

from application.run_launcher import RunLauncher
from application.run_registry import RunRegistry
from application.status_reporter import StatusReporter
from domain.run_status import RunStatusReport, StatusReason


class StopAllRuns:
    """Stops all live runs first, then reports each `stopped` with reason `shutdown`."""

    def __init__(
        self,
        registry: RunRegistry,
        launcher: RunLauncher,
        reporter: StatusReporter,
        stop_timeout_s: float,
        logger: logging.Logger,
    ) -> None:
        """Receive the collaborators and the time each run gets to stop."""
        self._registry = registry
        self._launcher = launcher
        self._reporter = reporter
        self._stop_timeout_s = stop_timeout_s
        self._logger = logger

    def execute(self) -> None:
        """Stop the runs before any report is sent, so a failing broker cannot leave a process behind."""
        reports: list[RunStatusReport] = []
        for record in self._registry.live_records():
            self._launcher.stop(record.run_id, self._stop_timeout_s)
            reports.append(record.stop(StatusReason.SHUTDOWN))
        for report in reports:
            self._reporter.report(report)
            self._logger.info("run stopped by shutdown", extra={"run_id": str(report.run_id)})
