"""The closed candles a run keeps for its strategy: one bounded window per declared timeframe."""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping

from domain.candle import Candle
from domain.errors import InvalidCandleError, UndeclaredTimeframeError
from domain.timeframe import Timeframe


class CandleWindows:
    """Newest-last windows of closed candles; the run adds candles, the strategy only reads them."""

    def __init__(self, depths: Mapping[Timeframe, int]) -> None:
        """Create one empty window per timeframe, holding at most `depths[timeframe]` candles."""
        self._windows = {timeframe: deque[Candle](maxlen=depth) for timeframe, depth in depths.items()}

    def add(self, candle: Candle) -> None:
        """Append a closed candle to the window of its timeframe, dropping the oldest when full."""
        if not candle.is_closed:
            raise InvalidCandleError("only closed candles enter a window (no look-ahead)")
        self._window(candle.timeframe).append(candle)

    def closed(self, timeframe: Timeframe | str, count: int) -> list[Candle]:
        """Return the newest `count` candles of the window (fewer when it holds fewer), newest last."""
        window = self._window(timeframe)
        if count < 1:
            return []
        return list(window)[-count:]

    def latest_closed(self, timeframe: Timeframe | str) -> Candle | None:
        """Return the newest candle of the window, or None while it is empty."""
        window = self._window(timeframe)
        return window[-1] if window else None

    def _window(self, timeframe: Timeframe | str) -> deque[Candle]:
        try:
            window = self._windows.get(Timeframe(timeframe))
        except ValueError:
            window = None
        if window is None:
            raise UndeclaredTimeframeError(f"timeframe {timeframe!r} is not declared by the strategy")
        return window
