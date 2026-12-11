"""`CandleRangeHistory` that reads from the endpoint fitting the mode of the source of `market-data`."""

from __future__ import annotations

from adapters.market_data_source_client import MarketDataSourceClient, SourceMode
from application.candle_range_history import CandleRangeHistory
from domain.candle import Candle
from domain.history_request import HistoryRequest


class SourceModeRangeHistory(CandleRangeHistory):
    """Reads the range from the endpoint of the source's mode.

    In replay mode the imported candles (MS-37: the published ones lack the period before the replay
    started), otherwise the published candles. The mode is read at the first request and kept.
    """

    def __init__(
        self, source: MarketDataSourceClient, replay: CandleRangeHistory, published: CandleRangeHistory
    ) -> None:
        """Receive the source client and the two range readers."""
        self._source = source
        self._replay = replay
        self._published = published
        self._chosen: CandleRangeHistory | None = None

    def closed_candles(self, instrument: str, request: HistoryRequest) -> list[Candle]:
        """Return every closed candle of the range, oldest first, from the endpoint of the mode."""
        return self._history().closed_candles(instrument, request)

    def _history(self) -> CandleRangeHistory:
        if self._chosen is None:
            replay = self._source.read().mode is SourceMode.REPLAY
            self._chosen = self._replay if replay else self._published
        return self._chosen
