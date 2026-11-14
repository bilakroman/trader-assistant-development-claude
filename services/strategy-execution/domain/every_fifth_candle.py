"""The built-in strategy `every-fifth-candle`."""

from __future__ import annotations

from domain.candle import Candle
from domain.errors import InvalidStrategyConfigurationError
from domain.event_draft import EventContent, EventDetails, EventDraft, EventType
from domain.strategy import Strategy

DEFAULT_INTERVAL = 5


class EveryFifthCandle(Strategy):
    """Marks every n-th closed candle since the run started."""

    def __init__(self, n: int = DEFAULT_INTERVAL) -> None:
        """Create the strategy; `n` is the marker interval."""
        if n < 1:
            raise InvalidStrategyConfigurationError(f"n must be at least 1, got {n}")
        self._interval = n
        self._count = 0

    def on_candle(self, candle: Candle) -> list[EventDraft]:
        """Count the candle; on every n-th one return a MARKER at the candle's open time."""
        self._count += 1
        if self._count % self._interval != 0:
            return []
        return [
            EventDraft(
                type=EventType.MARKER,
                event_time=candle.open_time,
                content=EventContent(text=str(self._count)),
                details=EventDetails(
                    instrument=candle.instrument, timeframe=candle.timeframe, price=candle.close
                ),
            )
        ]
