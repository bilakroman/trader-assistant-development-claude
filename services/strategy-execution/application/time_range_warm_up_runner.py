"""Serves the requests of a strategy's time-range warm-up from the history of `market-data`."""

from __future__ import annotations

from collections import deque
from datetime import datetime

from application.analysis_start import AnalysisStart
from application.candle_range_history import CandleRangeHistory
from application.errors import StartRejectedError, TimeframeNotServedError, WarmUpRequestError
from application.warm_up_outcome import WarmUpOutcome
from domain.candle import Candle
from domain.candle_windows import CandleWindows
from domain.history_request import HistoryRequest
from domain.strategy import Strategy
from domain.stream_progress import StreamProgress
from domain.time_range_warm_up import TimeRangeWarmUp


class TimeRangeWarmUpRunner:
    """Runs the protocol of `TimeRangeWarmUp`: start moment, requests, answers, drafts of the end state."""

    def __init__(self, history: CandleRangeHistory, start: AnalysisStart, instrument: str) -> None:
        """Receive the range port, the source of the start moment and the instrument of the run."""
        self._history = history
        self._start = start
        self._instrument = instrument

    def fill(
        self,
        strategy: Strategy,
        warm_up: TimeRangeWarmUp,
        windows: CandleWindows,
        progress: StreamProgress,
    ) -> WarmUpOutcome:
        """Serve every request, fill the windows, seed the progress; return the candles read and the drafts.

        Only candles complete by the start moment are served (no look-ahead). A timeframe that
        `market-data` does not serve rejects the start.
        """
        analysis_start = self._start.moment()
        pending = deque(warm_up.first_requests(analysis_start))
        received: dict[str, dict[datetime, Candle]] = {}
        total = 0
        while pending:
            request = pending.popleft()
            candles = self._read(strategy, request, analysis_start)
            total += len(candles)
            received.setdefault(request.timeframe.value, {}).update((c.open_time, c) for c in candles)
            pending.extend(warm_up.on_history(request, candles))
        drafts = tuple(warm_up.finish())
        for by_time in received.values():
            self._take_over(sorted(by_time.values(), key=lambda c: c.open_time), windows, progress)
        return WarmUpOutcome(total, drafts)

    def _read(self, strategy: Strategy, request: HistoryRequest, analysis_start: datetime) -> list[Candle]:
        if request.timeframe not in strategy.history:
            raise WarmUpRequestError(f"{request.timeframe.value} is not declared by {strategy.id}")
        if request.end > analysis_start:
            raise WarmUpRequestError(
                f"{request.timeframe.value} up to {request.end.isoformat()} is after the start moment "
                f"{analysis_start.isoformat()}"
            )
        try:
            candles = self._history.closed_candles(self._instrument, request)
        except TimeframeNotServedError as error:
            raise StartRejectedError(
                f"{self._instrument} {request.timeframe.value} is not served: {error}"
            ) from error
        duration = request.timeframe.duration
        return [c for c in candles if c.is_closed and c.open_time + duration <= analysis_start]

    @staticmethod
    def _take_over(candles: list[Candle], windows: CandleWindows, progress: StreamProgress) -> None:
        if not candles:
            return
        for candle in candles:
            windows.add(candle)
        progress.seed_time_range(candles[-1])
