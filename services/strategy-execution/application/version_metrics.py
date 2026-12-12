"""Port: counters of the missed, late and recovered versions of a run (TD-17)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from domain.timeframe import Timeframe
from domain.version_incident import VersionIncidentKind


class VersionMetrics(ABC):
    """Counts the version incidents a run saw."""

    @abstractmethod
    def version_incident(self, kind: VersionIncidentKind, timeframe: Timeframe) -> None:
        """Count one incident of the given kind and timeframe."""
