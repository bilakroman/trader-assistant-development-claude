"""`CandleRangeHistory` over `GET /internal/v1/imported-candles`: imported candles (replay mode, MS-37)."""

from __future__ import annotations

from datetime import datetime

from adapters.candle_list_reader import CandleListReader
from adapters.market_data_http import MarketDataHttp
from application.candle_range_history import CandleRangeHistory
from domain.candle import Candle
from domain.history_request import HistoryRequest

IMPORTED_CANDLES_PATH = "/internal/v1/imported-candles"
PAGE_LIMIT = 5000


class ImportedCandleRangeClient(CandleRangeHistory):
    """Reads a range page by page from its start: an answer holds its oldest `PAGE_LIMIT` candles.

    The candles do not depend on the replay cursor; the caller bounds the range by its start moment.
    """

    def __init__(self, reader: CandleListReader) -> None:
        """Receive the reader of candle lists."""
        self._reader = reader

    def closed_candles(self, instrument: str, request: HistoryRequest) -> list[Candle]:
        """Return every closed candle of the range, oldest first."""
        candles: list[Candle] = []
        start = request.start
        while start < request.end:
            page = self._page(instrument, request, start)
            candles.extend(page)
            if len(page) < PAGE_LIMIT:
                break
            start = page[-1].open_time + request.timeframe.duration
        return [candle for candle in candles if candle.is_closed]

    def _page(self, instrument: str, request: HistoryRequest, start: datetime) -> list[Candle]:
        query: dict[str, str | int] = {
            "instrument": instrument,
            "timeframe": request.timeframe.value,
            "from": MarketDataHttp.timestamp(start),
            "to": MarketDataHttp.timestamp(request.end),
            "limit": PAGE_LIMIT,
        }
        return self._reader.read(IMPORTED_CANDLES_PATH, query)
