"""Candle durations known to the contracts."""

from __future__ import annotations

from datetime import timedelta
from enum import StrEnum

MINUTES_PER_TIMEFRAME = {"M1": 1, "M3": 3, "M5": 5, "M15": 15, "H1": 60}


class Timeframe(StrEnum):
    """Timeframes of `common.schema.json`; compares equal to its contract code (`"M5"`)."""

    M1 = "M1"
    M3 = "M3"
    M5 = "M5"
    M15 = "M15"
    H1 = "H1"

    @property
    def duration(self) -> timedelta:
        """Length of one candle of the timeframe; a candle is complete at `open_time + duration`."""
        return timedelta(minutes=MINUTES_PER_TIMEFRAME[self.value])
