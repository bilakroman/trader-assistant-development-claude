"""The aligned slots of the candles of a timeframe (streams.md, candles rule 6: aligned in UTC)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from domain.timeframe import Timeframe

M1_STEP = timedelta(minutes=1)


class TimeframeSlots:
    """Where the candle of a timeframe that holds a minute opens, and which minutes it holds."""

    def __init__(self, timeframe: Timeframe) -> None:
        """Work on the slots of `timeframe`."""
        self._timeframe = timeframe
        self._seconds = int(timeframe.duration.total_seconds())

    def open_of(self, moment: datetime) -> datetime:
        """Return the `open_time` of the candle that holds `moment`."""
        seconds = int(moment.timestamp())
        return datetime.fromtimestamp(seconds - seconds % self._seconds, UTC)

    def last_minute(self, open_time: datetime) -> datetime:
        """Return the `open_time` of the last M1 candle of the candle opened at `open_time`."""
        return open_time + self._timeframe.duration - M1_STEP

    def minutes(self, open_time: datetime) -> list[datetime]:
        """Return the M1 minutes of the candle opened at `open_time`, oldest first."""
        count = self._seconds // int(M1_STEP.total_seconds())
        return [open_time + M1_STEP * index for index in range(count)]
