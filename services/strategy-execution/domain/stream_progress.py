"""Idempotent, rewind-aware admission of the candle versions of the streams a run reads."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from domain.candle import Candle
from domain.errors import StreamRewoundError

NO_SEQUENCE = 0


@dataclass(frozen=True)
class _Applied:
    """The last applied version of a stream."""

    sequence: int
    open_time: datetime
    is_closed: bool


class StreamProgress:
    """Remembers, per timeframe, the last applied candle version (streams.md, candles rules 2, 5 and 9).

    A newer version of the candle applied last is admitted while that candle is open; once it is closed, a
    version of the same candle is a duplicate.
    """

    def __init__(self) -> None:
        """Start with nothing applied."""
        self._last: dict[str, _Applied] = {}
        self._warm_up_end: dict[str, datetime] = {}
        self._overlapping: set[str] = set()

    def seed(self, candle: Candle) -> None:
        """Take over a warm-up candle as the last applied one of its stream."""
        self._last[candle.timeframe] = _Applied(candle.sequence, candle.open_time, is_closed=True)
        self._warm_up_end[candle.timeframe] = candle.open_time

    def seed_time_range(self, candle: Candle) -> None:
        """Take over the newest candle of a time-range warm-up as the end of its stream's warm-up.

        Only its `open_time` counts: imported candles carry no sequence of the stream. The live versions not
        later than it are dropped until a later one is admitted: the start moment of a time-range warm-up is
        read after the subscription, so its last candles may also come from the topic.
        """
        self._last[candle.timeframe] = _Applied(NO_SEQUENCE, candle.open_time, is_closed=True)
        self._warm_up_end[candle.timeframe] = candle.open_time
        self._overlapping.add(candle.timeframe)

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
        """Return True when the version is new and in order; raise `StreamRewoundError` on a rewind."""
        if candle.timeframe in self._overlapping:
            if candle.open_time <= self._warm_up_end[candle.timeframe]:
                return False
            self._overlapping.discard(candle.timeframe)
        previous = self._last.get(candle.timeframe)
        if previous is not None and not self._follows(previous, candle):
            return False
        self._last[candle.timeframe] = _Applied(candle.sequence, candle.open_time, candle.is_closed)
        return True

    @staticmethod
    def _follows(previous: _Applied, candle: Candle) -> bool:
        if candle.sequence <= previous.sequence:
            return False
        if candle.open_time == previous.open_time:
            return not previous.is_closed
        if candle.open_time < previous.open_time:
            raise StreamRewoundError(
                f"{candle.timeframe} candle {candle.open_time.isoformat()} is earlier than "
                f"the previous one {previous.open_time.isoformat()}"
            )
        return True
