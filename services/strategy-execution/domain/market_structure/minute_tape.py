"""The M1 versions a run keeps for the recovery of the higher timeframes (MS-29, MS-32)."""

from __future__ import annotations

from datetime import datetime, timedelta

from domain.candle import Candle
from domain.market_structure.errors import InvalidMarkupInputError
from domain.timeframe import Timeframe

DEFAULT_KEPT = timedelta(hours=2)


class MinuteTape:
    """The latest version of every M1 candle of the last `kept` period, by its minute."""

    def __init__(self, kept: timedelta = DEFAULT_KEPT) -> None:
        """Keep the M1 candles of the last `kept` period (at least one H1 candle and its predecessor)."""
        self._kept = kept
        self._minutes: dict[datetime, Candle] = {}
        self._newest: datetime | None = None

    def record(self, candle: Candle) -> None:
        """Take an M1 version; a version of an older minute than the kept period is ignored."""
        if candle.timeframe != Timeframe.M1:
            raise InvalidMarkupInputError(f"the tape keeps M1 candles, got {candle.timeframe}")
        if self._newest is not None and candle.open_time < self._newest - self._kept:
            return
        self._minutes[candle.open_time] = candle
        if self._newest is None or candle.open_time > self._newest:
            self._newest = candle.open_time
            self._forget_old()

    def at(self, minute: datetime) -> Candle | None:
        """Return the latest version of the M1 candle of `minute`, or None."""
        return self._minutes.get(minute)

    def between(self, start: datetime, last: datetime) -> list[Candle]:
        """Return the kept M1 candles with `start <= open_time <= last`, oldest first."""
        return sorted(
            (candle for minute, candle in self._minutes.items() if start <= minute <= last),
            key=lambda candle: candle.open_time,
        )

    def newest(self) -> datetime | None:
        """Return the newest minute kept, or None while empty."""
        return self._newest

    def _forget_old(self) -> None:
        if self._newest is None:
            return
        boundary = self._newest - self._kept
        for minute in [minute for minute in self._minutes if minute < boundary]:
            del self._minutes[minute]
