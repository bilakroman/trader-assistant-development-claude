"""A flag shared between the supervisor and the run process."""

from __future__ import annotations

from multiprocessing.synchronize import Event

from application.signals import ReadinessSignal, StopSignal


class SharedFlag(StopSignal, ReadinessSignal):
    """Wraps a `multiprocessing` event; used as stop request and as readiness announcement."""

    def __init__(self, event: Event) -> None:
        """Wrap the event."""
        self._event = event

    def set(self) -> None:
        """Raise the flag."""
        self._event.set()

    def is_set(self) -> bool:
        """Tell whether the flag is raised."""
        return self._event.is_set()

    def mark_ready(self) -> None:
        """Raise the flag as readiness announcement."""
        self._event.set()
