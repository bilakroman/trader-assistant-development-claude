"""Port: counter of published strategy events, shared with the run process."""

from __future__ import annotations

from abc import ABC, abstractmethod


class EventMetrics(ABC):
    """Counts events a run published."""

    @abstractmethod
    def event_published(self) -> None:
        """Count one published event."""
