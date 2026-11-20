"""The executor's record of one run it was asked to start."""

from __future__ import annotations

import uuid
from enum import Enum

from domain.errors import InvalidRunTransitionError
from domain.run import Run
from domain.run_status import ReportedState, RunStatusReport, StatusReason


class RunPhase(Enum):
    """Life cycle of a run from the executor's point of view."""

    STARTING = "starting"
    RUNNING = "running"
    STOPPED = "stopped"
    FAILED = "failed"


class RunRecord:
    """Remembers a run and what was reported about it; owns the transitions and builds the reports."""

    def __init__(
        self,
        run: Run,
        start_command_id: uuid.UUID,
        phase: RunPhase = RunPhase.STARTING,
        reason: StatusReason | None = None,
        detail: str | None = None,
    ) -> None:
        """Create a record, by default of a run whose process is being started."""
        self._run = run
        self._start_command_id = start_command_id
        self._phase = phase
        self._reason = reason
        self._detail = detail

    @classmethod
    def rejected(cls, run: Run, start_command_id: uuid.UUID, detail: str) -> RunRecord:
        """Record a run that was never started because its command could not be carried out."""
        return cls(run, start_command_id, RunPhase.FAILED, StatusReason.START_REJECTED, detail)

    @property
    def run_id(self) -> uuid.UUID:
        """Identifier of the run."""
        return self._run.run_id

    @property
    def run(self) -> Run:
        """The run description."""
        return self._run

    @property
    def phase(self) -> RunPhase:
        """Current phase."""
        return self._phase

    @property
    def is_live(self) -> bool:
        """True while the run process is expected to exist."""
        return self._phase in (RunPhase.STARTING, RunPhase.RUNNING)

    @property
    def is_starting(self) -> bool:
        """True until the run process was seen consuming."""
        return self._phase is RunPhase.STARTING

    def confirm_running(self) -> RunStatusReport:
        """Move STARTING -> RUNNING; the report answers the start command."""
        if self._phase is not RunPhase.STARTING:
            raise InvalidRunTransitionError(f"cannot confirm a run in phase {self._phase.value}")
        self._phase = RunPhase.RUNNING
        return RunStatusReport(self.run_id, ReportedState.RUNNING, None, self._start_command_id)

    def stop(self, reason: StatusReason, command_id: uuid.UUID | None = None) -> RunStatusReport:
        """Move a live run to STOPPED."""
        self._require_live("stop")
        self._phase = RunPhase.STOPPED
        self._reason = reason
        return RunStatusReport(self.run_id, ReportedState.STOPPED, reason, command_id)

    def fail(self, reason: StatusReason, detail: str | None = None) -> RunStatusReport:
        """Move a live run to FAILED; a rejected start answers the start command."""
        self._require_live("fail")
        self._phase = RunPhase.FAILED
        self._reason = reason
        self._detail = detail
        answered = self._start_command_id if reason is StatusReason.START_REJECTED else None
        return RunStatusReport(self.run_id, ReportedState.FAILED, reason, answered, detail)

    def current_status(self, command_id: uuid.UUID | None) -> RunStatusReport | None:
        """Return the status to answer `command_id` with; None while the process has not started consuming."""
        if self._phase is RunPhase.STARTING:
            return None
        if self._phase is RunPhase.RUNNING:
            return RunStatusReport(self.run_id, ReportedState.RUNNING, None, command_id)
        if self._phase is RunPhase.STOPPED:
            return RunStatusReport(self.run_id, ReportedState.STOPPED, self._reason, command_id)
        return RunStatusReport(self.run_id, ReportedState.FAILED, self._reason, command_id, self._detail)

    def _require_live(self, action: str) -> None:
        if not self.is_live:
            raise InvalidRunTransitionError(f"cannot {action} a run in phase {self._phase.value}")
