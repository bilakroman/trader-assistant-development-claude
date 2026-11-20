"""The demo strategy `demo-sell`."""

from __future__ import annotations

from decimal import Decimal

from domain.candle import Candle
from domain.event_draft import EventDraft, EventType
from domain.protected_signal import ProtectedSignal
from domain.signal_counter import SignalCounter
from domain.strategy import Strategy
from domain.strategy_context import StrategyContext
from domain.timeframe import Timeframe

STRATEGY_ID = "demo-sell"
INTERVAL = 12
STOP_LOSS_FACTOR = Decimal("1.002")
TAKE_PROFIT_FACTOR = Decimal("0.996")


class DemoSell(Strategy):
    """Signals SELL on every twelfth closed M5 candle since the run started."""

    def __init__(self) -> None:
        """Declare M5 with a warm-up depth of one candle."""
        super().__init__(STRATEGY_ID, Timeframe.M5, (), {Timeframe.M5: 1})
        self._counter = SignalCounter(INTERVAL)
        self._signal = ProtectedSignal(EventType.SELL, STOP_LOSS_FACTOR, TAKE_PROFIT_FACTOR)

    def on_candle(self, candle: Candle, context: StrategyContext) -> list[EventDraft]:
        """Return `SELL n/12` on the candles that are a multiple of twelve."""
        number = self._counter.advance()
        if number is None:
            return []
        return [self._signal.on(candle, f"SELL {number}")]
