"""The warm-up of the market structure module by time (MS-22, MS-24, MS-26; lead, question 4)."""

from __future__ import annotations

from datetime import datetime, timedelta

from domain.candle import Candle
from domain.event_draft import EventDraft
from domain.history_request import HistoryRequest
from domain.market_structure.marker_drafts import MarkerDrafts
from domain.market_structure.market_structure import MarketStructure
from domain.market_structure.minute_tape import MinuteTape
from domain.market_structure.slots import TimeframeSlots
from domain.market_structure.timeframe_versions import TimeframeVersions
from domain.market_structure.version_builder import VersionBuilder, VersionFeed
from domain.time_range_warm_up import TimeRangeWarmUp
from domain.timeframe import Timeframe

WARM_UP_DEPTH = timedelta(days=30)
LOWER_TIMEFRAMES = (Timeframe.M5, Timeframe.M3)


class StructureWarmUp(TimeRangeWarmUp):
    """Reads H1 and M1 of the month before the start, then M5 and M3 from the pairs of H1 (MS-24).

    Each history candle of H1, M5 and M3 is taken as the versions rebuilt from its M1 candles, minute by
    minute, closed by the history candle itself, so that every extremum gets the minute of its M1 candle
    (MS-26, MS-39). A candle without M1 candles is one version at its `open_time`. The candles still open at
    the start (all candles of the range when the history has none) are rebuilt from the M1 candles after the
    last closed one. The changes are not emitted; at the
    end the kept state is emitted as `create` drafts (MS-26).
    """

    def __init__(
        self,
        structure: MarketStructure,
        versions: tuple[TimeframeVersions, ...],
        tape: MinuteTape,
        builder: VersionBuilder,
        drafts: MarkerDrafts,
    ) -> None:
        """Share the structure, the per-timeframe versions and the tape with the live run."""
        self._structure = structure
        self._versions = {item.timeframe: item for item in versions}
        self._tape = tape
        self._builder = builder
        self._drafts = drafts
        self._start: datetime | None = None
        self._minutes: dict[datetime, Candle] = {}
        self._answers: dict[Timeframe, list[Candle]] = {}
        self._answered: set[Timeframe] = set()
        self._starts: dict[Timeframe, datetime] = {}
        self._instrument = ""

    def first_requests(self, analysis_start: datetime) -> list[HistoryRequest]:
        """Ask for H1 and M1 of the month before the start."""
        self._start = analysis_start
        begin = analysis_start - WARM_UP_DEPTH
        return [
            HistoryRequest(Timeframe.H1, begin, analysis_start),
            HistoryRequest(Timeframe.M1, begin, analysis_start),
        ]

    def on_history(self, request: HistoryRequest, candles: list[Candle]) -> list[HistoryRequest]:
        """Keep the answer; after H1 and M1 take H1 and ask for M5 and M3; after both take them."""
        if candles:
            self._instrument = candles[0].instrument
        self._answered.add(request.timeframe)
        self._starts[request.timeframe] = request.start
        if request.timeframe is Timeframe.M1:
            self._minutes.update((candle.open_time, candle) for candle in candles)
        else:
            self._answers[request.timeframe] = candles
        if request.timeframe in (Timeframe.H1, Timeframe.M1) and self._has(Timeframe.H1, Timeframe.M1):
            self._take_closed(Timeframe.H1)
            return self._lower_requests(request.start)
        if request.timeframe in LOWER_TIMEFRAMES and self._has(*LOWER_TIMEFRAMES):
            for timeframe in LOWER_TIMEFRAMES:
                self._take_closed(timeframe)
        return []

    def finish(self) -> list[EventDraft]:
        """Take the candles open at the start, hand the last M1 candles to the tape, return the state."""
        for timeframe in (*LOWER_TIMEFRAMES, Timeframe.H1):
            self._take_open(timeframe)
        for minute in sorted(self._minutes):
            self._tape.record(self._minutes[minute])
        self._minutes = {}
        self._answers = {}
        return [self._drafts.draft(marker, self._instrument) for marker in self._structure.snapshot()]

    def _has(self, *timeframes: Timeframe) -> bool:
        return self._answered.issuperset(timeframes)

    def _lower_requests(self, begin: datetime) -> list[HistoryRequest]:
        if self._start is None:
            return []
        earliest = self._structure.lower_warm_up_start()
        start = begin if earliest is None or earliest < begin else earliest
        requests = []
        for timeframe in LOWER_TIMEFRAMES:
            aligned = TimeframeSlots(timeframe).open_of(start)
            if aligned < self._start:
                requests.append(HistoryRequest(timeframe, aligned, self._start))
        return requests

    def _take_closed(self, timeframe: Timeframe) -> None:
        slots = TimeframeSlots(timeframe)
        for closed in sorted(self._answers.get(timeframe, []), key=lambda candle: candle.open_time):
            minutes = [
                self._minutes[minute] for minute in slots.minutes(closed.open_time) if minute in self._minutes
            ]
            self._feed(timeframe, self._builder.history_versions(closed, minutes))

    def _take_open(self, timeframe: Timeframe) -> None:
        if timeframe not in self._starts:
            return
        closed = self._answers.get(timeframe, [])
        after = max((candle.open_time for candle in closed), default=None)
        boundary = after + timeframe.duration if after is not None else self._starts[timeframe]
        minutes = [self._minutes[minute] for minute in sorted(self._minutes) if minute >= boundary]
        self._feed(timeframe, self._builder.open_versions(timeframe, minutes))

    def _feed(self, timeframe: Timeframe, feeds: list[VersionFeed]) -> None:
        versions = self._versions[timeframe]
        for feed in feeds:
            taken = versions.take_history(feed.candle, feed.minute)
            if taken is not None:
                self._structure.on_version(taken.candle, taken.minute)
