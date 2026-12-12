"""Facts about the versions of a timeframe that a live run reports for counting and logging (TD-17)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from domain.timeframe import Timeframe


class VersionIncidentKind(StrEnum):
    """What happened to an expected version."""

    MISSED = "missed"
    """No real version came by its deadline, or a later real one skipped it."""

    LATE = "late"
    """A real version came for an expected version already missed, taken or not."""

    RECOVERED = "recovered"
    """A missed version was rebuilt from the candles of a lower timeframe."""


@dataclass(frozen=True)
class VersionIncident:
    """One case: its kind, the timeframe and the M1 minute the expected version reflects."""

    kind: VersionIncidentKind
    timeframe: Timeframe
    minute: datetime
