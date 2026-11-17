"""Port: counters of the service's own HTTP endpoints."""

from __future__ import annotations

from abc import ABC, abstractmethod


class HttpMetrics(ABC):
    """Observes served HTTP requests."""

    @abstractmethod
    def request_served(self, method: str, route: str, status: int, duration_s: float) -> None:
        """Record one request."""
