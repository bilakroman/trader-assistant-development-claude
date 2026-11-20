"""Detection of a newly closed candle of an extra timeframe."""

from __future__ import annotations

from datetime import datetime

from domain.candle import Candle
from domain.strategy_context import StrategyContext
from domain.timeframe import Timeframe


class NewCandleWatch:
    """Remembers the latest closed candle of one timeframe seen at the previous call."""

    def __init__(self, timeframe: Timeframe) -> None:
        """Watch `timeframe`; nothing is remembered yet."""
        self._timeframe = timeframe
        self._called = False
        self._seen_open_time: datetime | None = None

    def newly_closed(self, context: StrategyContext) -> Candle | None:
        """Return the latest closed candle if it differs from the previous call's; never on the first call."""
        latest = context.latest_closed(self._timeframe)
        open_time = latest.open_time if latest is not None else None
        first_call = not self._called
        self._called = True
        changed = open_time != self._seen_open_time
        self._seen_open_time = open_time
        if first_call or not changed:
            return None
        return latest
