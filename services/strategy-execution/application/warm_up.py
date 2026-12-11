"""Warm-up: fill the windows of a run from the history of `market-data` before the first live candle."""

from __future__ import annotations

from application.candle_history import CandleHistory
from application.errors import StartRejectedError, TimeframeNotServedError
from application.time_range_warm_up_runner import TimeRangeWarmUpRunner
from application.warm_up_outcome import WarmUpOutcome
from domain.candle_windows import CandleWindows
from domain.strategy import Strategy
from domain.stream_progress import StreamProgress


class WarmUp:
    """Warms a strategy up by its declaration: by time when it has a time-range warm-up, else by counts."""

    def __init__(self, history: CandleHistory, instrument: str, by_time: TimeRangeWarmUpRunner) -> None:
        """Receive the count history port, the instrument of the run and the runner of time-range warm-ups."""
        self._history = history
        self._instrument = instrument
        self._by_time = by_time

    def fill(self, strategy: Strategy, windows: CandleWindows, progress: StreamProgress) -> WarmUpOutcome:
        """Fill the windows and seed the progress; return the candles read and the drafts to publish."""
        time_range = strategy.time_range_warm_up()
        if time_range is not None:
            return self._by_time.fill(strategy, time_range, windows, progress)
        return WarmUpOutcome(self._fill_by_count(strategy, windows, progress), ())

    def _fill_by_count(self, strategy: Strategy, windows: CandleWindows, progress: StreamProgress) -> int:
        """Read, for every declared timeframe, as many newest closed candles as the strategy needs.

        The strategy is not called: this warm-up emits nothing about the past. A timeframe that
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
