"""The demo strategy `demo-message`."""

from __future__ import annotations

from decimal import Decimal

from domain.candle import Candle
from domain.event_draft import EventContent, EventDetails, EventDraft, EventType
from domain.new_candle_watch import NewCandleWatch
from domain.strategy import Strategy
from domain.strategy_context import StrategyContext
from domain.timeframe import Timeframe

STRATEGY_ID = "demo-message"
H1_HISTORY = 2


class DemoMessage(Strategy):
    """Reports every closed H1 candle once, on the first M5 candle that sees it."""

    def __init__(self) -> None:
        """Declare M5 as main timeframe and H1 as context."""
        super().__init__(
            STRATEGY_ID, Timeframe.M5, (Timeframe.H1,), {Timeframe.M5: 1, Timeframe.H1: H1_HISTORY}
        )
        self._watch = NewCandleWatch(Timeframe.H1)

    def on_candle(self, candle: Candle, context: StrategyContext) -> list[EventDraft]:
        """Return a MESSAGE with the OHLC of an H1 candle that closed since the previous call."""
        hour = self._watch.newly_closed(context)
        if hour is None:
            return []
        text = (
            f"H1 closed: O {self._plain(hour.open)} H {self._plain(hour.high)} "
            f"L {self._plain(hour.low)} C {self._plain(hour.close)}"
        )
        return [
            EventDraft(
                type=EventType.MESSAGE,
                event_time=candle.open_time,
                content=EventContent(text=text),
                details=EventDetails(instrument=candle.instrument, timeframe=candle.timeframe),
            )
        ]

    @staticmethod
    def _plain(value: Decimal) -> str:
        return format(value, "f")
