"""Serves the live supervision of a strategy: the current instant and the live history reads."""

from __future__ import annotations

from application.candle_range_history import CandleRangeHistory
from application.clock import Clock
from application.errors import HistoryUnavailableError, TimeframeNotServedError
from domain.candle import Candle
from domain.event_draft import EventDraft
from domain.history_request import HistoryRequest
from domain.live_supervision import LiveSupervision


class LiveSupervisor:
    """Hands the instant to a strategy while no candle arrives and reads the ranges it asks for.

    A range that cannot be read is answered with no candles: the strategy goes on without it (MS-32: there is
    nothing to recover); the history port logs the request and its result (MS-34).
    """

    def __init__(self, history: CandleRangeHistory, clock: Clock, instrument: str) -> None:
        """Receive the range port, the clock and the instrument of the run."""
        self._history = history
        self._clock = clock
        self._instrument = instrument

    def after_candle(self, supervision: LiveSupervision) -> list[EventDraft]:
        """Serve the ranges asked for after a candle; return the drafts their answers released."""
        drafts: list[EventDraft] = []
        requests = supervision.requests()
        while requests:
            for request in requests:
                drafts.extend(supervision.on_history(request, self._closed(request)))
            requests = supervision.requests()
        return drafts

    def on_idle(self, supervision: LiveSupervision) -> list[EventDraft]:
        """Hand the current instant to the strategy, then serve what it asks for; return the drafts."""
        drafts = supervision.on_moment(self._clock.now())
        drafts.extend(self.after_candle(supervision))
        return drafts

    def _closed(self, request: HistoryRequest) -> list[Candle]:
        try:
            candles = self._history.closed_candles(self._instrument, request)
        except (HistoryUnavailableError, TimeframeNotServedError):
            return []
        return [candle for candle in candles if candle.is_closed]
