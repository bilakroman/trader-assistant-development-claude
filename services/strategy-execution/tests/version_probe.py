"""A test strategy that declares every candle version and a time-range warm-up (proves T-I7-04-1, items 1-3).

Main timeframe M1, extra M5 and H1. Warm-up in the manner of MS-24: H1 over the 30 days before the start,
then M5 from the open of the highest H1 candle of the answer up to the start. At the end of the warm-up it
creates one marker for that H1 high, at the M1 minute of the H1 candle's open. Live, it records every version
it receives and, when a version of H1 goes above the marked high, updates the marker with the `open_time` of
the M1 candle seen last (rule 5: the M1 candle to which the event relates, possibly open) and
`details.timeframe` H1.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from domain.candle import Candle
from domain.candle_delivery import CandleDelivery
from domain.event_draft import EventContent, EventDetails, EventDraft, EventType, MarkerAction
from domain.history_request import HistoryRequest
from domain.strategy import Strategy
from domain.strategy_context import StrategyContext
from domain.time_range_warm_up import TimeRangeWarmUp
from domain.timeframe import Timeframe

STRATEGY_ID = "version-probe"
H1_DEPTH = timedelta(days=30)
INSTRUMENT = "EURUSD"


class VersionProbe(Strategy, TimeRangeWarmUp):
    """Records what it receives; the run serves its warm-up requests."""

    def __init__(self) -> None:
        super().__init__(
            STRATEGY_ID,
            Timeframe.M1,
            (Timeframe.M5, Timeframe.H1),
            {Timeframe.M1: 1, Timeframe.M5: 2, Timeframe.H1: 2},
            CandleDelivery.EVERY_VERSION,
        )
        self.analysis_start: datetime | None = None
        self.answers: list[tuple[HistoryRequest, list[Candle]]] = []
        self.received: list[Candle] = []
        self._high: Candle | None = None
        self._minute: datetime | None = None

    def time_range_warm_up(self) -> TimeRangeWarmUp:
        return self

    def first_requests(self, analysis_start: datetime) -> list[HistoryRequest]:
        self.analysis_start = analysis_start
        return [HistoryRequest(Timeframe.H1, analysis_start - H1_DEPTH, analysis_start)]

    def on_history(self, request: HistoryRequest, candles: list[Candle]) -> list[HistoryRequest]:
        self.answers.append((request, candles))
        if request.timeframe is not Timeframe.H1 or not candles or self.analysis_start is None:
            return []
        self._high = max(candles, key=lambda c: c.high)
        return [HistoryRequest(Timeframe.M5, self._high.open_time, self.analysis_start)]

    def finish(self) -> list[EventDraft]:
        if self._high is None:
            return []
        return [self._marker(MarkerAction.CREATE, self._high.open_time, f"H1 high {self._high.high}")]

    def on_candle(self, candle: Candle, context: StrategyContext) -> list[EventDraft]:
        self.received.append(candle)
        if candle.timeframe == Timeframe.M1:
            self._minute = candle.open_time
        if candle.timeframe != Timeframe.H1 or self._high is None or self._minute is None:
            return []
        if candle.high <= self._high.high:
            return []
        return [self._marker(MarkerAction.UPDATE, self._minute, f"H1 high {self._high.high} crossed")]

    def marker_id(self) -> str:
        assert self._high is not None
        return f"H1:level:{self._high.open_time:%Y%m%dT%H%M}:high"

    def _marker(self, action: MarkerAction, event_time: datetime, text: str) -> EventDraft:
        assert self._high is not None
        return EventDraft(
            EventType.MARKER,
            event_time,
            EventContent(text),
            EventDetails(
                INSTRUMENT,
                Timeframe.H1.value,
                Decimal(self._high.high),
                marker_id=self.marker_id(),
                marker_action=action,
            ),
        )
