"""Port: the candles of a time range, read from the history of `market-data`."""

from __future__ import annotations

from abc import ABC, abstractmethod

from domain.candle import Candle
from domain.history_request import HistoryRequest


class CandleRangeHistory(ABC):
    """Every time-range history request of a run goes through this port (market-structure.md MS-34, MS-37)."""

    @abstractmethod
    def closed_candles(self, instrument: str, request: HistoryRequest) -> list[Candle]:
        """Return every closed candle of the range, oldest first, however many pages it takes.

        Raises `TimeframeNotServedError` when the instrument or timeframe is not served and
        `HistoryUnavailableError` when the history cannot be read.
        """
