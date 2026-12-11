"""The strategy interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping

from domain.candle import Candle
from domain.candle_delivery import CandleDelivery
from domain.errors import InvalidStrategyConfigurationError
from domain.event_draft import EventDraft
from domain.live_supervision import LiveSupervision
from domain.strategy_context import StrategyContext
from domain.time_range_warm_up import TimeRangeWarmUp
from domain.timeframe import Timeframe


class Strategy(ABC):
    """A pure decision rule: candles in, event drafts out.

    A strategy has no access to I/O, time or randomness other than through its arguments.

    Events (contracts/streams.md, `strategy.events.v1` rules 5 and 6): the strategy sets `event_time` to
    the `open_time` of the candle of its main timeframe to which the event relates (that candle may still be
    open), `details.timeframe` to the timeframe to which the event relates, and on a `MARKER` that creates,
    updates or hides a marker `details.marker_id` and `details.marker_action`.
    """

    def __init__(
        self,
        strategy_id: str,
        timeframe: Timeframe,
        extra_timeframes: tuple[Timeframe, ...],
        history: Mapping[Timeframe, int],
        delivery: CandleDelivery = CandleDelivery.CLOSED,
    ) -> None:
        """Declare the catalog id, the timeframes, the depth of each and which candle versions it receives.

        `history` is the number of closed candles the context keeps per timeframe; a strategy without a
        time-range warm-up is also warmed up with that many newest closed candles.
        """
        if set(history) != {timeframe, *extra_timeframes}:
            raise InvalidStrategyConfigurationError("history must name exactly the declared timeframes")
        if any(depth < 1 for depth in history.values()):
            raise InvalidStrategyConfigurationError("every history depth must be at least 1")
        self._id = strategy_id
        self._timeframe = timeframe
        self._extra_timeframes = extra_timeframes
        self._history = dict(history)
        self._delivery = delivery

    @property
    def id(self) -> str:
        """Catalog id."""
        return self._id

    @property
    def timeframe(self) -> Timeframe:
        """Main timeframe: the strategy decides on its closed candles."""
        return self._timeframe

    @property
    def extra_timeframes(self) -> tuple[Timeframe, ...]:
        """Timeframes the strategy reads as context."""
        return self._extra_timeframes

    @property
    def history(self) -> Mapping[Timeframe, int]:
        """Closed candles needed per declared timeframe (warm-up depth)."""
        return dict(self._history)

    @property
    def delivery(self) -> CandleDelivery:
        """Which candle messages the strategy receives."""
        return self._delivery

    def receives(self, candle: Candle) -> bool:
        """Tell whether the run calls `on_candle` with this candle of a declared timeframe."""
        return self._delivery.passes(candle, self._timeframe.value)

    def time_range_warm_up(self) -> TimeRangeWarmUp | None:
        """Return the time-range warm-up of the strategy, or None when it warms up by `history` counts.

        A strategy that needs a warm-up by time overrides this; the default is the warm-up by counts, during
        which the strategy is not called.
        """
        return None

    def live_supervision(self) -> LiveSupervision | None:
        """Return the live supervision of the strategy, or None when it needs only the candles.

        A strategy that needs time (deadlines) or live history reads overrides this; the default needs none.
        """
        return None

    @abstractmethod
    def on_candle(self, candle: Candle, context: StrategyContext) -> list[EventDraft]:
        """Handle one candle the strategy receives (see `delivery`); called once per candle version, in order.

        With `CandleDelivery.CLOSED` these are the closed candles of the main timeframe; with
        `CandleDelivery.EVERY_VERSION` every version of every declared timeframe in the order of the topic.
        """
