"""The time-range warm-up: a pure protocol between a strategy and its run (lead's decision 3, iteration 7)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from domain.candle import Candle
from domain.event_draft import EventDraft
from domain.history_request import HistoryRequest


class TimeRangeWarmUp(ABC):
    """A warm-up whose depth depends on time and on the data (market-structure.md MS-22, MS-24, MS-26).

    The run asks, the strategy answers; the strategy never reads the history itself:
    1. `first_requests` with the start moment of the analysis returns the first ranges to read;
    2. the run reads each range (closed candles complete by the start moment only, oldest first, every
       page) and hands them to `on_history`, which may return further ranges (for example M5 and M3 after H1);
    3. when no request is left, `finish` returns the events that show the state at the end of the warm-up.
    Nothing else is emitted during the warm-up. Every bound must lie at or before the start moment.
    """

    @abstractmethod
    def first_requests(self, analysis_start: datetime) -> list[HistoryRequest]:
        """Return the first ranges to read; `analysis_start` is the moment the analysis starts (UTC)."""

    @abstractmethod
    def on_history(self, request: HistoryRequest, candles: list[Candle]) -> list[HistoryRequest]:
        """Take the closed candles of one answered request, oldest first; return further ranges or none."""

    @abstractmethod
    def finish(self) -> list[EventDraft]:
        """End the warm-up; return the drafts that show the state kept at this moment (MS-26)."""
