"""Warm-up: fill the windows of a run from the history of `market-data` before the first live candle."""

from __future__ import annotations

from application.candle_history import CandleHistory
from application.errors import StartRejectedError, TimeframeNotServedError
from domain.candle_windows import CandleWindows
from domain.strategy import Strategy
from domain.stream_progress import StreamProgress


class WarmUp:
    """Reads, for every declared timeframe, as many closed candles as the strategy needs."""

    def __init__(self, history: CandleHistory, instrument: str) -> None:
        """Receive the history port and the instrument of the run."""
        self._history = history
        self._instrument = instrument

    def fill(self, strategy: Strategy, windows: CandleWindows, progress: StreamProgress) -> int:
        """Fill the windows, seed the progress with the last candle of each stream; return the candles read.

        The strategy is not called: warm-up emits nothing about the past. A timeframe that
        `market-data` does not serve rejects the start.
        """
        total = 0
        for timeframe, depth in strategy.history.items():
            try:
                candles = self._history.closed_candles(self._instrument, timeframe, depth)
            except TimeframeNotServedError as error:
                raise StartRejectedError(
                    f"{self._instrument} {timeframe.value} is not served: {error}"
                ) from error
            for candle in candles:
                windows.add(candle)
                progress.seed(candle)
            total += len(candles)
        return total
