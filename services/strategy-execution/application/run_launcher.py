"""Port: start a run and report its state."""

from __future__ import annotations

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
    """Boundary replaced later by command-driven launch and by a Kubernetes job."""

    @abstractmethod
    def launch(self, run: Run) -> None:
        """Start the run in its own execution unit."""

    @abstractmethod
    def report(self) -> RunReport:
        """Return the current state of the execution unit."""

    @abstractmethod
    def stop(self, timeout_s: float) -> None:
        """Ask the run to finish and wait up to `timeout_s`; force it afterwards."""
