"""The log of history requests (market-structure.md MS-34): a decorator of the `CandleRangeHistory` port."""

from __future__ import annotations

import logging
from enum import Enum

from application.candle_range_history import CandleRangeHistory
from application.clock import Clock
from application.errors import HistoryUnavailableError, TimeframeNotServedError
from domain.candle import Candle
from domain.history_request import HistoryRequest

LOG_MESSAGE = "history request"


class HistoryResult(Enum):
    """The result of a history request as MS-34 names it."""

    COMPLETE = "complete"
    PARTIAL = "partial"
    NO_DATA = "no data"

    @classmethod
    def of(cls, request: HistoryRequest, candles: list[Candle]) -> HistoryResult:
        """Judge the answer against the number of candles the range can hold."""
        if not candles:
            return cls.NO_DATA
        if len(candles) >= request.slots():
            return cls.COMPLETE
        return cls.PARTIAL


class LoggedCandleRangeHistory(CandleRangeHistory):
    """Logs every request with its time, range, instrument, timeframe, reason, warm-up mark and result."""

    def __init__(self, inner: CandleRangeHistory, clock: Clock, logger: logging.Logger, run_id: str) -> None:
        """Wrap the port that reads; the clock gives the time of the request."""
        self._inner = inner
        self._clock = clock
        self._logger = logger
        self._run_id = run_id

    def closed_candles(self, instrument: str, request: HistoryRequest) -> list[Candle]:
        """Read through the wrapped port and log one line, also when the read fails (then re-raise)."""
        requested_at = self._clock.now()
        try:
            candles = self._inner.closed_candles(instrument, request)
        except (HistoryUnavailableError, TimeframeNotServedError) as error:
            self._log(requested_at.isoformat(), instrument, request, HistoryResult.NO_DATA, 0, str(error))
            raise
        result = HistoryResult.of(request, candles)
        self._log(requested_at.isoformat(), instrument, request, result, len(candles), None)
        return candles

    def _log(
        self,
        requested_at: str,
        instrument: str,
        request: HistoryRequest,
        result: HistoryResult,
        candles: int,
        error: str | None,
    ) -> None:
        fields: dict[str, object] = {
            "run_id": self._run_id,
            "requested_at": requested_at,
            "range_from": request.start.isoformat(),
            "range_to": request.end.isoformat(),
            "instrument": instrument,
            "timeframe": request.timeframe.value,
            "reason": request.purpose.value,
            "warm_up": request.purpose.is_warm_up(),
            "result": result.value,
            "candles": candles,
        }
        if error is not None:
            fields["error"] = error
        level = logging.INFO if error is None else logging.WARNING
        self._logger.log(level, LOG_MESSAGE, extra=fields)
