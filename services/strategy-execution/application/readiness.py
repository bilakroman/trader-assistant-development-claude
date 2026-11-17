"""Readiness of the executor: command consumer connected and Kafka reachable. Independent of runs."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence


class ReadinessCheck(ABC):
    """One condition of readiness."""

    @abstractmethod
    def is_ready(self) -> bool:
        """Tell whether the condition holds now."""


class AllReady(ReadinessCheck):
    """Ready when every check is ready."""

    def __init__(self, checks: Sequence[ReadinessCheck]) -> None:
        """Receive the checks."""
        self._checks = tuple(checks)

    def is_ready(self) -> bool:
        """Tell whether all checks hold."""
        return all(check.is_ready() for check in self._checks)
