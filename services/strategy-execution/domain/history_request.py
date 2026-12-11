"""A request of a strategy for the candles of a time range: in a time-range warm-up or in a live recovery."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from domain.errors import InvalidHistoryRequestError
from domain.timeframe import Timeframe


class HistoryPurpose(Enum):
    """Why the history is read (market-structure.md MS-34: the reason; the warm-up is marked apart)."""

    WARM_UP = "warm-up"
    MISSING_CANDLE = "candle did not arrive"
    MISSING_VERSION = "version did not arrive"

    def is_warm_up(self) -> bool:
        """Tell whether the request belongs to the warm-up."""
        return self is HistoryPurpose.WARM_UP


@dataclass(frozen=True)
class HistoryRequest:
    """The closed candles of `timeframe` with `start <= open_time < end` (half-open, as `market-data`)."""

    timeframe: Timeframe
    start: datetime
    end: datetime
    purpose: HistoryPurpose = HistoryPurpose.WARM_UP

    def __post_init__(self) -> None:
        """Reject naive bounds and an empty or inverted range."""
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise InvalidHistoryRequestError("start and end must be timezone-aware (UTC)")
        if self.start >= self.end:
            raise InvalidHistoryRequestError(
                f"start {self.start.isoformat()} must be earlier than end {self.end.isoformat()}"
            )

    def slots(self) -> int:
        """Return how many candles of the timeframe the range can hold."""
        return (self.end - self.start) // self.timeframe.duration
