"""REST adapter of the `CandleHistory` port: `GET /api/v1/candles` of `market-data`."""

from __future__ import annotations

from adapters.candle_list_reader import CandleListReader
from application.candle_history import CandleHistory
from domain.candle import Candle
from domain.timeframe import Timeframe

CANDLES_PATH = "/api/v1/candles"
MAX_LIMIT = 1000


class MarketDataHistoryClient(CandleHistory):
    """Reads the newest candles of a stream and keeps the closed ones."""

    def __init__(self, reader: CandleListReader) -> None:
        """Receive the reader of candle lists."""
        self._reader = reader

    def closed_candles(self, instrument: str, timeframe: Timeframe, limit: int) -> list[Candle]:
        """Return up to `limit` newest closed candles, oldest first."""
        query: dict[str, str | int] = {
            "instrument": instrument,
            "timeframe": timeframe.value,
            "limit": min(limit, MAX_LIMIT),
        }
        return [candle for candle in self._reader.read(CANDLES_PATH, query) if candle.is_closed]
