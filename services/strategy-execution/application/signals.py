"""Ports: signals between the supervisor and the run process."""

from __future__ import annotations

from abc import ABC, abstractmethod


class StopSignal(ABC):
    """Asks the run to finish gracefully."""

    @abstractmethod
    def is_set(self) -> bool:
        """Tell whether a stop was requested."""


class ReadinessSignal(ABC):
    """Tells the supervisor that the run is consuming."""

    @abstractmethod
    def mark_ready(self) -> None:
        """Announce readiness."""
