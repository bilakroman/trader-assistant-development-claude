"""Whether the candles of the chart equal the candles REST serves."""

from __future__ import annotations

from acceptance.browser import ChartPage, PageState
from acceptance.candlereader import CandleReader
from acceptance.polling import Poller

TAIL_CANDLES = 60
POLL_S = 0.5
DEFAULT_TIMEOUT_S = 60.0


class ChartSync:
    """Waits until the chart shows what REST holds."""

    def __init__(self, page: ChartPage, reader: CandleReader, timeframe: str) -> None:
        """Compare the chart of `timeframe` with REST."""
        self._page = page
        self._reader = reader
        self._timeframe = timeframe

    def equals_rest(self, *, exact: bool, timeout_s: float = DEFAULT_TIMEOUT_S) -> PageState:
        """Wait for the chart's newest candle to be a candle of REST with the same close.

        While a replay runs the chart and REST cannot be read at one instant: the newest candle of the
        chart must be one of the newest candles of REST. With `exact` (the data has ended) it must be the
        newest one.
        """
        return Poller(POLL_S).until(
            lambda: self._probe(exact), timeout_s, f"the {self._timeframe} chart to equal REST"
        )

    def _probe(self, exact: bool) -> PageState | None:
        state = self._page.state()
        tail = self._reader.latest(self._timeframe, 1 if exact else TAIL_CANDLES)
        if not tail or state.chart_timeframe != self._timeframe or not state.last_open_time:
            return None
        by_time = {str(c["open_time"]): str(c["close"]) for c in tail}
        return state if by_time.get(state.last_open_time) == state.last_close else None
