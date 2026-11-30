"""Whether the candles of the chart equal the candles REST serves; the pages at the end of the data."""

from __future__ import annotations

import time
from collections.abc import Mapping
from datetime import timedelta

from acceptance.browser import ChartPage, PageState
from acceptance.candlereader import CandleReader
from acceptance.polling import Poller
from acceptance.runs import parse_time

TAIL_CANDLES = 60
POLL_S = 0.5
DEFAULT_TIMEOUT_S = 60.0
CANDLES_PATH = "/api/v1/candles"
TIMEFRAME_LENGTHS = {
    "M1": timedelta(minutes=1),
    "M5": timedelta(minutes=5),
    "M15": timedelta(minutes=15),
    "H1": timedelta(hours=1),
}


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


class ReloadedHistory:
    """The chart after the page loaded its history again (a reconnect): no candle twice."""

    def __init__(self, page: ChartPage, timeframe: str) -> None:
        """The chart of `timeframe` on page."""
        self._page = page
        self._timeframe = timeframe

    def has_no_duplicates(self, minimum: int) -> None:
        """After the page loaded its history again: the chart holds at least `minimum` candles and no more
        than the REST answer the page received plus the candles opened after the newest candle of that answer
        (one per timeframe length up to the chart's newest candle); a larger count means duplicates."""
        state = self._page.state()
        history = self._page.traffic.last_items(CANDLES_PATH)
        newest = parse_time(str(history[-1]["open_time"]))
        opened_after = (parse_time(state.last_open_time) - newest) // TIMEFRAME_LENGTHS[self._timeframe]
        most = len(history) + max(opened_after, 0)
        assert minimum <= state.candle_count <= most, (
            f"{state.candle_count} candles after reloading, at most {most} expected ({len(history)} of REST, "
            f"newest {history[-1]['open_time']}, chart's newest {state.last_open_time})"
        )


class EndOfDataWatch:
    """AC-I3-08: from the last candle on, every page shows `fresh` and `connected` without a break.

    The watch starts when the source reports `finished` (the last candle has been published) and lasts until
    every page shows `replay-finished` and at least `fresh_for_s` have passed since the last candle; a page
    that once showed `replay-finished` keeps showing it.
    """

    def __init__(self, pages: Mapping[str, ChartPage], fresh_for_s: float, finished_within_s: float) -> None:
        """Watch pages (by timeframe): fresh for fresh_for_s, `replay-finished` within finished_within_s."""
        self._pages = pages
        self._fresh_for_s = fresh_for_s
        self._finished_within_s = finished_within_s

    def watch(self, last_candle_at: float) -> None:
        """Assert the pages from last_candle_at (monotonic seconds) on."""
        finished: set[str] = set()
        while True:
            elapsed = time.monotonic() - last_candle_at
            for timeframe, page in self._pages.items():
                state = page.state()
                assert state.freshness == "fresh", (
                    f"{timeframe}: data-freshness is {state.freshness} {elapsed:.1f} s after the last candle"
                )
                assert state.connection_status == "connected", (
                    f"{timeframe}: connection-status is {state.connection_status} {elapsed:.1f} s after the "
                    "last candle"
                )
                if state.replay_finished:
                    finished.add(timeframe)
                assert timeframe not in finished or state.replay_finished, (
                    f"{timeframe}: replay-finished disappeared {elapsed:.1f} s after the last candle"
                )
            if len(finished) == len(self._pages) and elapsed >= self._fresh_for_s:
                return
            assert elapsed < self._finished_within_s or len(finished) == len(self._pages), (
                f"replay-finished is not visible within {self._finished_within_s:.0f} s on "
                f"{sorted(set(self._pages) - finished)}"
            )
            time.sleep(POLL_S)
