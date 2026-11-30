"""Candle durations known to the contracts."""

from __future__ import annotations

from enum import StrEnum


class Timeframe(StrEnum):
    """Timeframes of `common.schema.json`; compares equal to its contract code (`"M5"`)."""

    M1 = "M1"
    M3 = "M3"
    M5 = "M5"
    M15 = "M15"
    H1 = "H1"
