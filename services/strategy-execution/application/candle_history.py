"""Port: the closed candles that were published before the run started."""

from __future__ import annotations

from abc import ABC, abstractmethod

from domain.candle import Candle
from domain.timeframe import Timeframe


class CandleHistory(ABC):
    """Reads recent closed candles from `market-data`."""

    @abstractmethod
    def closed_candles(self, instrument: str, timeframe: Timeframe, limit: int) -> list[Candle]:
        """Return up to `limit` newest closed candles, oldest first.

        Raises `TimeframeNotServedError` when the instrument or timeframe is not served and
        `HistoryUnavailableError` when the history cannot be read.
        """
