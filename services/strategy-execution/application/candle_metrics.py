"""Port: counter of the candles a run processed, shared with the supervisor."""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum


class TimeframeRole(Enum):
    """Whether a processed candle was of the main or of an extra timeframe."""

    MAIN = "main"
    EXTRA = "extra"


class CandleMetrics(ABC):
    """Counts the closed candles a run applied."""

    @abstractmethod
    def candle_processed(self, role: TimeframeRole) -> None:
        """Count one closed candle of the given role."""
