"""Idempotent, rewind-aware admission of the closed candles of the streams a run reads."""

from __future__ import annotations

from datetime import datetime

from domain.candle import Candle
from domain.errors import StreamRewoundError


class StreamProgress:
    """Remembers, per timeframe, the last applied closed candle (contracts/streams.md, candles rules 5 and 9)."""

    def __init__(self) -> None:
        """Start with nothing applied."""
        self._last: dict[str, tuple[int, datetime]] = {}
        self._warm_up_end: dict[str, datetime] = {}

    def seed(self, candle: Candle) -> None:
        """Take over a warm-up candle as the last applied one of its stream."""
        self._last[candle.timeframe] = (candle.sequence, candle.open_time)
        self._warm_up_end[candle.timeframe] = candle.open_time

    def admit_buffered(self, candle: Candle) -> bool:
        """Like `admit`, for a candle received while the warm-up was read.

        A buffered candle that is not later than the last warm-up candle of its stream is already in the
        windows and is dropped; it is not a rewind.
        """
        warm_up_end = self._warm_up_end.get(candle.timeframe)
        if warm_up_end is not None and candle.open_time <= warm_up_end:
            return False
        return self.admit(candle)

    def admit(self, candle: Candle) -> bool:
        """Return True when the closed candle is new and in order; raise `StreamRewoundError` on a rewind."""
        previous = self._last.get(candle.timeframe)
        if previous is not None:
            last_sequence, last_open_time = previous
            if candle.sequence <= last_sequence or candle.open_time == last_open_time:
                return False
            if candle.open_time < last_open_time:
                raise StreamRewoundError(
                    f"{candle.timeframe} candle {candle.open_time.isoformat()} is earlier than "
                    f"the previous one {last_open_time.isoformat()}"
                )
        self._last[candle.timeframe] = (candle.sequence, candle.open_time)
        return True
