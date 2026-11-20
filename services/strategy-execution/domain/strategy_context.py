"""What a strategy may look at: a read-only view of the closed candles of a run."""

from __future__ import annotations

from domain.candle import Candle
from domain.candle_windows import CandleWindows
from domain.timeframe import Timeframe


class StrategyContext:
    """Immutable view over `CandleWindows`; holds closed candles only, none from the future."""

    def __init__(self, windows: CandleWindows) -> None:
        """Wrap the windows the run keeps up to date."""
        self._windows = windows

    def closed(self, timeframe: Timeframe, count: int) -> list[Candle]:
        """Return the newest `count` closed candles, newest last (the main window has the current one)."""
        return self._windows.closed(timeframe, count)

    def latest_closed(self, timeframe: Timeframe) -> Candle | None:
        """Return the newest closed candle of the timeframe, or None before any arrived."""
        return self._windows.latest_closed(timeframe)
