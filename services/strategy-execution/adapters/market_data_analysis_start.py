"""`AnalysisStart` from the source of `market-data`: the replay cursor, or the clock of the run."""

from __future__ import annotations

from datetime import datetime

from adapters.market_data_source_client import MarketDataSourceClient, SourceMode
from application.analysis_start import AnalysisStart
from application.clock import Clock
from application.errors import HistoryUnavailableError
from domain.timeframe import Timeframe


class MarketDataAnalysisStart(AnalysisStart):
    """The start moment by the mode of the source.

    Replay mode: the end of the last published M1 candle (`cursor_time` + 1 minute; the first imported minute
    before any was published). Generator mode: the run's clock. Read once, when the warm-up starts, after the
    run subscribed to the topic, so that no candle falls between the history and the live data.
    """

    def __init__(self, source: MarketDataSourceClient, clock: Clock) -> None:
        """Receive the source client and the clock of the run."""
        self._source = source
        self._clock = clock

    def moment(self) -> datetime:
        """Return the start moment of the analysis (UTC)."""
        state = self._source.read()
        if state.mode is not SourceMode.REPLAY:
            return self._clock.now()
        if state.cursor_time is not None:
            return state.cursor_time + Timeframe.M1.duration
        if state.data_first_time is not None:
            return state.data_first_time
        raise HistoryUnavailableError("the replay source has no imported data")
