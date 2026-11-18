"""Port: start, observe and stop the execution units of runs."""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum

from domain.run import Run


class RunStatus(Enum):
    """What the launcher knows about the run's execution unit."""

    NOT_LAUNCHED = "not-launched"
    STARTING = "starting"
    CONSUMING = "consuming"
    EXITED = "exited"


@dataclass(frozen=True)
class RunReport:
    """Snapshot of a launched run."""

    status: RunStatus
    exit_code: int | None = None


class RunLauncher(ABC):
    """Boundary replaced later by a Kubernetes job launcher."""

    @abstractmethod
    def launch(self, run: Run) -> None:
        """Start the run in its own execution unit; raise `CapacityReachedError` when full."""

    @abstractmethod
    def report(self, run_id: uuid.UUID) -> RunReport:
        """Return the current state of the run's execution unit."""

    @abstractmethod
    def stop(self, run_id: uuid.UUID, timeout_s: float) -> None:
        """Ask the run to finish and wait up to `timeout_s`; force it afterwards; free its capacity."""

    @abstractmethod
    def release(self, run_id: uuid.UUID) -> None:
        """Forget an execution unit that already ended."""
