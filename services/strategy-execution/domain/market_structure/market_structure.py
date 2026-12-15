"""The structure of the three marked timeframes H1, M5, M3 with its storage and its marker events."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from domain.candle import Candle
from domain.market_structure.changes import MarkupChange, PairClosed
from domain.market_structure.errors import InvalidMarkupInputError
from domain.market_structure.markers import MarkerEvent, MarkerTranslator
from domain.market_structure.timeframe_markup import TimeframeMarkup
from domain.market_structure.values import TrendDirection
from domain.timeframe import Timeframe

STORED_H1_PAIRS = 4
WARM_UP_H1_PAIRS = 2


@dataclass(frozen=True)
class StructureUpdate:
    """What one version changed: the changes of its timeframe and the marker events of all timeframes."""

    timeframe: Timeframe
    changes: tuple[MarkupChange, ...]
    markers: tuple[MarkerEvent, ...]


class MarketStructure:
    """H1, M5 and M3 marked independently (MS-3) and kept together (MS-27).

    H1 is kept whole. M5 and M3 keep only what is not earlier than the earliest level of the last 4 closed
    pairs of H1; whenever an H1 pair closes, the older levels of M5 and M3 are dropped and their markers
    hidden (MS-41).
    """

    def __init__(self, h1: TimeframeMarkup, m5: TimeframeMarkup, m3: TimeframeMarkup) -> None:
        """Keep the markups of H1, M5 and M3."""
        for markup, expected in ((h1, Timeframe.H1), (m5, Timeframe.M5), (m3, Timeframe.M3)):
            if markup.timeframe is not expected:
                raise InvalidMarkupInputError(f"the {expected} markup marks {markup.timeframe}")
        self._h1 = h1
        self._lower = (m5, m3)
        self._markups = {Timeframe.H1: h1, Timeframe.M5: m5, Timeframe.M3: m3}
        self._translators = {timeframe: MarkerTranslator(timeframe) for timeframe in self._markups}

    def on_version(self, candle: Candle, minute: datetime) -> StructureUpdate:
        """Take one version of an H1, M5 or M3 candle produced in `minute` (M1 `open_time`)."""
        timeframe = self._timeframe_of(candle)
        changes = self._markups[timeframe].on_version(candle, minute)
        markers = list(self._translators[timeframe].translate(changes, minute))
        if timeframe is Timeframe.H1 and any(isinstance(change, PairClosed) for change in changes):
            markers.extend(self._forget_old_lower_levels(minute))
        return StructureUpdate(timeframe, changes, tuple(markers))

    def snapshot(self) -> tuple[MarkerEvent, ...]:
        """`create` events of what is kept now (MS-26): H1, then M5, then M3, each ordered by minute."""
        events: list[MarkerEvent] = []
        for timeframe, markup in self._markups.items():
            events.extend(self._translators[timeframe].snapshot(markup.state()))
        return tuple(events)

    def lower_warm_up_start(self) -> datetime | None:
        """Return the earliest level of the last two closed H1 pairs (MS-24); `None` when fewer."""
        return self._h1.earliest_minute_of_last_pairs(WARM_UP_H1_PAIRS)

    def trend(self, timeframe: Timeframe) -> TrendDirection | None:
        """Return the current trend of a marked timeframe (MS-19); `None` before its first trend."""
        return self._markups[self._known(timeframe)].trend()

    def _forget_old_lower_levels(self, minute: datetime) -> list[MarkerEvent]:
        boundary = self._h1.earliest_minute_of_last_pairs(STORED_H1_PAIRS)
        if boundary is None:
            return []
        events: list[MarkerEvent] = []
        for markup in self._lower:
            dropped = markup.forget_before(boundary)
            translator = self._translators[markup.timeframe]
            events.extend(translator.hidden(dropped.levels, minute))
            events.extend(translator.hidden_internals(dropped.internals, minute))
            events.extend(translator.hidden_externals(boundary, minute))
        return events

    def _timeframe_of(self, candle: Candle) -> Timeframe:
        for timeframe in self._markups:
            if candle.timeframe == timeframe:
                return timeframe
        raise InvalidMarkupInputError(
            f"{candle.timeframe} is not marked; the marked timeframes are H1, M5, M3"
        )

    def _known(self, timeframe: Timeframe) -> Timeframe:
        if timeframe not in self._markups:
            raise InvalidMarkupInputError(f"{timeframe} is not marked; the marked timeframes are H1, M5, M3")
        return timeframe
