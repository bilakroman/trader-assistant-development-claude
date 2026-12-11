"""Which candle messages a strategy receives (streams.md, `market.candles.v1`, contract set 1.4.0)."""

from __future__ import annotations

from enum import Enum

from domain.candle import Candle


class CandleDelivery(Enum):
    """The declaration of a strategy; the run and the source act on it.

    `CLOSED`: the strategy is called on the closed candles of its main timeframe; the closed candles of its
    extra timeframes are its context (the behaviour before contract set 1.4.0, kept by the demo strategies).
    `EVERY_VERSION`: the strategy is called on every version (`candle.updated` and `candle.closed`) of every
    declared timeframe, in the order of the topic; its context still holds closed candles only.
    """

    CLOSED = "closed"
    EVERY_VERSION = "every-version"

    def passes(self, candle: Candle, main_timeframe: str) -> bool:
        """Tell whether a candle of a declared timeframe is given to the strategy."""
        if self is CandleDelivery.EVERY_VERSION:
            return True
        return candle.is_closed and candle.timeframe == main_timeframe

    def passes_versions(self) -> bool:
        """Tell whether the source must pass the `candle.updated` versions too."""
        return self is CandleDelivery.EVERY_VERSION
