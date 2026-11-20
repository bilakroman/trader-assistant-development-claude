"""The demo strategy `demo-h1-direction`."""

from __future__ import annotations

from domain.candle import Candle
from domain.event_draft import EventContent, EventDetails, EventDraft, EventType
from domain.new_candle_watch import NewCandleWatch
from domain.strategy import Strategy
from domain.strategy_context import StrategyContext
from domain.timeframe import Timeframe

STRATEGY_ID = "demo-h1-direction"
H1_HISTORY = 2
UP_TEXT = "BUY: H1 up"
DOWN_TEXT = "SELL: H1 down"


class DemoH1Direction(Strategy):
    """Signals the direction of every newly closed H1 candle on the first M5 candle that sees it."""

    def __init__(self) -> None:
        """Declare M5 as main timeframe and H1 as context."""
        super().__init__(
            STRATEGY_ID, Timeframe.M5, (Timeframe.H1,), {Timeframe.M5: 1, Timeframe.H1: H1_HISTORY}
        )
        self._watch = NewCandleWatch(Timeframe.H1)

    def on_candle(self, candle: Candle, context: StrategyContext) -> list[EventDraft]:
        """Return BUY for an up hour, SELL for a down hour, nothing for a doji or when no hour closed."""
        hour = self._watch.newly_closed(context)
        if hour is None or hour.close == hour.open:
            return []
        event_type, text = (EventType.BUY, UP_TEXT) if hour.close > hour.open else (EventType.SELL, DOWN_TEXT)
        return [
            EventDraft(
                type=event_type,
                event_time=candle.open_time,
                content=EventContent(text=text),
                details=EventDetails(
                    instrument=candle.instrument, timeframe=candle.timeframe, price=candle.close
                ),
            )
        ]
