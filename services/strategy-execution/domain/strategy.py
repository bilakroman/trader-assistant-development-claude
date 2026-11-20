"""The strategy interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping

from domain.candle import Candle
from domain.errors import InvalidStrategyConfigurationError
from domain.event_draft import EventDraft
from domain.strategy_context import StrategyContext
from domain.timeframe import Timeframe


class Strategy(ABC):
    """A pure decision rule: closed candles in, event drafts out.

    A strategy has no access to I/O, time or randomness other than through its arguments.
    """

    def __init__(
        self,
        strategy_id: str,
        timeframe: Timeframe,
        extra_timeframes: tuple[Timeframe, ...],
        history: Mapping[Timeframe, int],
    ) -> None:
        """Declare the catalog id, the main and extra timeframes and the warm-up depth of each."""
        if set(history) != {timeframe, *extra_timeframes}:
            raise InvalidStrategyConfigurationError("history must name exactly the declared timeframes")
        if any(depth < 1 for depth in history.values()):
            raise InvalidStrategyConfigurationError("every history depth must be at least 1")
        self._id = strategy_id
        self._timeframe = timeframe
        self._extra_timeframes = extra_timeframes
        self._history = dict(history)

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

    @abstractmethod
    def on_candle(self, candle: Candle, context: StrategyContext) -> list[EventDraft]:
        """Handle one closed candle of the main timeframe; called once per candle, in order."""
