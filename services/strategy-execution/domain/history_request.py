"""A request of a strategy for the candles of a time range, made during a time-range warm-up."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from domain.errors import InvalidHistoryRequestError
from domain.timeframe import Timeframe


@dataclass(frozen=True)
class HistoryRequest:
    """The closed candles of `timeframe` with `start <= open_time < end` (half-open, as `market-data`)."""

    timeframe: Timeframe
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        """Reject naive bounds and an empty or inverted range."""
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise InvalidHistoryRequestError("start and end must be timezone-aware (UTC)")
        if self.start >= self.end:
            raise InvalidHistoryRequestError(
                f"start {self.start.isoformat()} must be earlier than end {self.end.isoformat()}"
            )
