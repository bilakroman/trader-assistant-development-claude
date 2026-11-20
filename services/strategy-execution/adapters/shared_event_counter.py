"""An event counter shared between the run processes and the supervisor."""

from __future__ import annotations

from multiprocessing.sharedctypes import Synchronized

from application.event_metrics import EventMetrics


class SharedEventCounter(EventMetrics):
    """Wraps a shared integer: run processes increment it, the supervisor reads the total."""

    def __init__(self, value: Synchronized[int]) -> None:
        """Wrap the shared integer (created from the same `multiprocessing` context as the processes)."""
        self._value = value

    def event_published(self) -> None:
        """Count one published event."""
        with self._value.get_lock():
            self._value.value += 1

    def total(self) -> int:
        """Events published by all runs since the supervisor started."""
        return int(self._value.value)
