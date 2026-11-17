"""Port: the code that executes a run inside its own process."""

from __future__ import annotations

from abc import ABC, abstractmethod

from application.event_metrics import EventMetrics
from application.signals import ReadinessSignal, StopSignal
from domain.run import Run


class RunWorker(ABC):
    """Wires and executes one run; must be picklable because it crosses a process boundary."""

    @abstractmethod
    def execute(
        self, run: Run, stop: StopSignal, readiness: ReadinessSignal, metrics: EventMetrics
    ) -> None:
        """Run until `stop` is set; raise on failure."""
