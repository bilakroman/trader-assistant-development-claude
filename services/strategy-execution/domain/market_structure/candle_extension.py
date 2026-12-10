"""The new prices of a candle version (MS-5, MS-6)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from domain.candle import Candle


class CandleExtension:
    """Remembers the open time and the high and low seen of the current candle of one timeframe.

    A version with a later `open_time` opens a new candle; a version with an earlier one is outdated. Only an
    extension of the candle is a new price; when both sides extended, the side farther from `close` goes first
    (the high first when both are equally far). Equal new high and low give one price.
    """

    def __init__(self) -> None:
        """Start before the first candle."""
        self._open_time: datetime | None = None
        self._seen_high: Decimal | None = None
        self._seen_low: Decimal | None = None

    def is_outdated(self, candle: Candle) -> bool:
        """Whether the version belongs to a candle older than the current one (it is dropped, MS-6)."""
        return self._open_time is not None and candle.open_time < self._open_time

    def new_prices(self, candle: Candle) -> tuple[Decimal, ...]:
        """Take a version that is not outdated; return its new prices in the order they are processed."""
        if self._open_time is None or candle.open_time > self._open_time:
            self._open_time = candle.open_time
            self._seen_high = None
            self._seen_low = None
        new_high = self._seen_high is None or candle.high > self._seen_high
        new_low = self._seen_low is None or candle.low < self._seen_low
        if new_high:
            self._seen_high = candle.high
        if new_low:
            self._seen_low = candle.low
        if new_high and new_low:
            return self._both(candle)
        if new_high:
            return (candle.high,)
        if new_low:
            return (candle.low,)
        return ()

    @staticmethod
    def _both(candle: Candle) -> tuple[Decimal, ...]:
        if candle.high == candle.low:
            return (candle.high,)
        if candle.close - candle.low > candle.high - candle.close:
            return (candle.low, candle.high)
        return (candle.high, candle.low)
