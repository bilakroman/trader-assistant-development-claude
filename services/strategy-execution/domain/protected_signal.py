"""A BUY or SELL event with a stop loss and a take profit at fixed shares of the price."""

from __future__ import annotations

from decimal import Decimal

from domain.candle import Candle
from domain.event_draft import EventContent, EventDetails, EventDraft, EventType
from domain.price import Price


class ProtectedSignal:
    """Builds the draft of a signal on the close of a candle; shared by the demo signal strategies."""

    def __init__(self, event_type: EventType, stop_loss_factor: Decimal, take_profit_factor: Decimal) -> None:
        """Receive the signal type and the factors applied to the close."""
        self._event_type = event_type
        self._stop_loss_factor = stop_loss_factor
        self._take_profit_factor = take_profit_factor

    def on(self, candle: Candle, text: str) -> EventDraft:
        """Return the signal for `candle` with the given text."""
        close = Price(candle.close)
        return EventDraft(
            type=self._event_type,
            event_time=candle.open_time,
            content=EventContent(text=text),
            details=EventDetails(
                instrument=candle.instrument,
                timeframe=candle.timeframe,
                price=candle.close,
                stop_loss=close.times(self._stop_loss_factor),
                take_profit=close.times(self._take_profit_factor),
            ),
        )
