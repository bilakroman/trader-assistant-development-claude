"""Port: messages from the executor to `strategy-management`."""

from __future__ import annotations

from abc import ABC, abstractmethod

from domain.run_status import RunStatusReport


class StatusReporter(ABC):
    """Delivers `run.status` and `executor.started`; returns after the broker confirmed."""

    @abstractmethod
    def report(self, status: RunStatusReport) -> None:
        """Send a `run.status` message."""

    @abstractmethod
    def announce_started(self) -> None:
        """Send `executor.started`: this executor process holds no runs."""
