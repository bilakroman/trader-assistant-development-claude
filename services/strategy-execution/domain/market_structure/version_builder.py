"""Versions of H1, M5 and M3 candles rebuilt from M1 candles (MS-32; streams.md, candles rule 6)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from domain.candle import Candle
from domain.market_structure.errors import InvalidMarkupInputError
from domain.market_structure.slots import TimeframeSlots
from domain.timeframe import Timeframe

RESTORED_SEQUENCE = 1


@dataclass(frozen=True)
class VersionFeed:
    """One version to take into the markup of its timeframe, with the M1 minute it reflects."""

    candle: Candle
    minute: datetime


class VersionBuilder:
    """Aggregates M1 candles into the version of a higher candle as `market-data` does.

    `open` is the open of the first M1 candle, `close` the close of the latest, `high` and `low` the extremes;
    a version known before (the base) is extended, never narrowed. A candle is closed when its last M1 slot
    is closed.
    """

    def __init__(self) -> None:
        """Start with no slots computed."""
        self._slots: dict[Timeframe, TimeframeSlots] = {}

    def rebuilt(
        self, timeframe: Timeframe, base: Candle | None, minutes: Sequence[Candle], minute: datetime
    ) -> Candle | None:
        """Return the version of the `timeframe` candle that holds `minute`, as of `minute`.

        `minutes` are M1 candles, oldest first; only those of the candle up to `minute` count. `base` is the
        version of the same candle taken before (ignored when it is another candle). None when no M1
        candle of the candle is known up to `minute`: there is nothing to recover.
        """
        slots = self._slots_of(timeframe)
        open_time = slots.open_of(minute)
        own = [candle for candle in minutes if open_time <= candle.open_time <= minute]
        if not own:
            return None
        if base is not None and base.open_time != open_time:
            base = None
        latest = own[-1]
        highs = [candle.high for candle in own]
        lows = [candle.low for candle in own]
        if base is not None:
            highs.append(base.high)
            lows.append(base.low)
        return Candle(
            instrument=latest.instrument,
            timeframe=timeframe.value,
            open_time=open_time,
            open=base.open if base is not None else own[0].open,
            high=max(highs),
            low=min(lows),
            close=latest.close,
            is_closed=latest.is_closed and latest.open_time == slots.last_minute(open_time),
            sequence=base.sequence if base is not None else RESTORED_SEQUENCE,
        )

    def history_versions(self, closed: Candle, minutes: Sequence[Candle]) -> list[VersionFeed]:
        """Return the versions of a closed history candle rebuilt minute by minute (lead, question 4).

        Every M1 candle of the candle gives one open version at its minute; the closed history candle itself
        is the last version, at the minute of the last M1 candle. Without M1 candles the closed candle is
        the only version, at its own `open_time`.
        """
        if closed.timeframe == Timeframe.M1:
            raise InvalidMarkupInputError("an M1 candle is not rebuilt from itself")
        own = [candle for candle in minutes if candle.open_time >= closed.open_time]
        feeds = self.open_versions(Timeframe(closed.timeframe), own, closing=False)
        feeds = [feed for feed in feeds if feed.candle.open_time == closed.open_time]
        if not feeds:
            return [VersionFeed(closed, closed.open_time)]
        return [*feeds[:-1], VersionFeed(closed, feeds[-1].minute)]

    def open_versions(
        self, timeframe: Timeframe, minutes: Sequence[Candle], closing: bool = True
    ) -> list[VersionFeed]:
        """Return one rebuilt version per M1 candle, oldest first, each extending the one before.

        With `closing` a version is closed when its last M1 slot is closed; without, every version is open.
        """
        slots = self._slots_of(timeframe)
        feeds: list[VersionFeed] = []
        current: Candle | None = None
        for candle in minutes:
            open_time = slots.open_of(candle.open_time)
            same = current is not None and current.open_time == open_time
            current = Candle(
                instrument=candle.instrument,
                timeframe=timeframe.value,
                open_time=open_time,
                open=current.open if same and current is not None else candle.open,
                high=max(current.high, candle.high) if same and current is not None else candle.high,
                low=min(current.low, candle.low) if same and current is not None else candle.low,
                close=candle.close,
                is_closed=closing and candle.is_closed and candle.open_time == slots.last_minute(open_time),
                sequence=RESTORED_SEQUENCE,
            )
            feeds.append(VersionFeed(current, candle.open_time))
        return feeds

    def _slots_of(self, timeframe: Timeframe) -> TimeframeSlots:
        slots = self._slots.get(timeframe)
        if slots is None:
            slots = self._slots[timeframe] = TimeframeSlots(timeframe)
        return slots
