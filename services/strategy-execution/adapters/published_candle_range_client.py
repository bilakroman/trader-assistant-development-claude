"""`CandleRangeHistory` over `GET /api/v1/candles` with from/to: the candles `market-data` has published."""

from __future__ import annotations

from datetime import datetime

from adapters.candle_list_reader import CandleListReader
from adapters.market_data_http import MarketDataHttp
from application.candle_range_history import CandleRangeHistory
from domain.candle import Candle
from domain.history_request import HistoryRequest

CANDLES_PATH = "/api/v1/candles"
PAGE_LIMIT = 1000


class PublishedCandleRangeClient(CandleRangeHistory):
    """Reads a range page by page from its end: an answer holds its newest `PAGE_LIMIT` candles."""

    def __init__(self, reader: CandleListReader) -> None:
        """Receive the reader of candle lists."""
        self._reader = reader

    def closed_candles(self, instrument: str, request: HistoryRequest) -> list[Candle]:
        """Return every closed candle of the range, oldest first."""
        pages: list[list[Candle]] = []
        end = request.end
        while True:
            page = self._page(instrument, request, end)
            pages.append(page)
            if len(page) < PAGE_LIMIT or page[0].open_time <= request.start:
                break
            end = page[0].open_time
        return [candle for page in reversed(pages) for candle in page if candle.is_closed]

    def _page(self, instrument: str, request: HistoryRequest, end: datetime) -> list[Candle]:
        query: dict[str, str | int] = {
            "instrument": instrument,
            "timeframe": request.timeframe.value,
            "from": MarketDataHttp.timestamp(request.start),
            "to": MarketDataHttp.timestamp(end),
            "limit": PAGE_LIMIT,
        }
        return self._reader.read(CANDLES_PATH, query)
