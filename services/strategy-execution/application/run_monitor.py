"""Observation of the run processes: `running` once consuming, `failed` when a process ended unasked."""

from __future__ import annotations

import logging

from application.run_exit_code import RunExitCode
from application.run_launcher import RunLauncher, RunStatus
from application.run_registry import RunRegistry
from application.status_reporter import StatusReporter
from domain.run_record import RunRecord
from domain.run_status import StatusReason


class RunMonitor:
    """Looks at every live run; never restarts one."""

    def __init__(
        self, registry: RunRegistry, launcher: RunLauncher, reporter: StatusReporter, logger: logging.Logger
    ) -> None:
        """Receive the collaborators."""
        self._registry = registry
        self._launcher = launcher
        self._reporter = reporter
        self._logger = logger

    def check(self) -> None:
        """Report what changed since the last call."""
        for record in self._registry.live_records():
            report = self._launcher.report(record.run_id)
            if report.status in (RunStatus.EXITED, RunStatus.NOT_LAUNCHED):
                self._report_exit(record, report.exit_code)
            elif report.status is RunStatus.CONSUMING and record.is_starting:
                self._reporter.report(record.confirm_running())
                self._logger.info("run consuming", extra={"run_id": str(record.run_id)})

    def _report_exit(self, record: RunRecord, exit_code: int | None) -> None:
        self._launcher.release(record.run_id)
        self._logger.error(
            "run process exited unexpectedly", extra={"run_id": str(record.run_id), "exit_code": exit_code}
        )
        known = RunExitCode.from_code(exit_code)
        if known is not None:
            self._reporter.report(record.fail(known.reason, known.detail))
            return
        self._reporter.report(
            record.fail(StatusReason.PROCESS_EXITED, f"process exited with code {exit_code}")
        )
