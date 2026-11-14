"""Supervision of one run: start, observe, stop; never restart."""

from __future__ import annotations

import logging

from application.run_launcher import RunLauncher, RunStatus
from domain.run import Run, RunState


class RunSupervisor:
    """Starts the run, notices an unexpected exit and reports readiness."""

    def __init__(self, run: Run, launcher: RunLauncher, logger: logging.Logger) -> None:
        """Receive the run and its collaborators."""
        self._run = run
        self._launcher = launcher
        self._logger = logger

    def start(self) -> None:
        """Launch the run; a failed launch marks the run failed and re-raises."""
        self._run.start()
        try:
            self._launcher.launch(self._run)
        except Exception:
            self._run.fail()
            raise
        self._logger.info("run launched", extra={"run_id": str(self._run.run_id)})

    def check(self) -> None:
        """Log once, at error level, when the run process exited without being asked to; no restart."""
        report = self._launcher.report()
        if report.status is RunStatus.EXITED and self._run.state is RunState.RUNNING:
            self._run.fail()
            self._logger.error(
                "run process exited unexpectedly",
                extra={"run_id": str(self._run.run_id), "exit_code": report.exit_code},
            )

    def is_ready(self) -> bool:
        """Ready when the run process is consuming."""
        return self._run.state is RunState.RUNNING and self._launcher.report().status is RunStatus.CONSUMING

    def stop(self, timeout_s: float) -> None:
        """Stop the run gracefully."""
        if self._run.state is RunState.RUNNING:
            self._run.stop()
        self._launcher.stop(timeout_s)
