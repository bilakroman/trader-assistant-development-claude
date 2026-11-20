"""Idempotent, rewind-aware admission of the closed candles of the streams a run reads."""

from __future__ import annotations

from datetime import datetime

from domain.candle import Candle
from domain.errors import StreamRewoundError


class StreamProgress:
    """Remembers, per timeframe, the last applied closed candle (contracts/streams.md, candles rules 5 and 9).

    Warm-up candles are applied with `seed`; later, the buffered messages that overlap with them are
    dropped because their sequence is not newer. A candle with a newer sequence but an earlier `open_time`
    means the data source started again.
    """

    def __init__(self) -> None:
        """Start with nothing applied."""
        self._last: dict[str, tuple[int, datetime]] = {}

    def seed(self, candle: Candle) -> None:
        """Take over a warm-up candle as the last applied one of its stream."""
        self._last[candle.timeframe] = (candle.sequence, candle.open_time)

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
