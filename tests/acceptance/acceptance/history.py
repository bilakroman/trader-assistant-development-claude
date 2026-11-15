"""Query parameters of the history requests the checks make, derived from the stack defaults."""

from __future__ import annotations

from datetime import datetime, timedelta

from acceptance.config import DeployDefaults

TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
TIMEFRAME = "M1"
CANDLE_DURATION = timedelta(minutes=1)


class HistoryQuery:
    """Builds the request for the first candles of the synthetic history (index 0 onwards)."""

    def __init__(self, defaults: DeployDefaults) -> None:
        """Read instrument and the synthetic time of candle 0 from the defaults."""
        self._instrument = defaults.value("GENERATOR_INSTRUMENT")
        self._start = datetime.strptime(defaults.value("GENERATOR_START_TIME"), TIMESTAMP_FORMAT)

    @property
    def instrument(self) -> str:
        """The instrument code of the generated stream."""
        return self._instrument

    @property
    def timeframe(self) -> str:
        """The timeframe of iteration 1."""
        return TIMEFRAME

    def first_candles(self, count: int) -> dict[str, str]:
        """Parameters selecting candles 0..count-1; the range is half-open, so `to` is candle count."""
        return {
            "instrument": self._instrument,
            "timeframe": TIMEFRAME,
            "from": self._start.strftime(TIMESTAMP_FORMAT),
            "to": (self._start + count * CANDLE_DURATION).strftime(TIMESTAMP_FORMAT),
            "limit": str(count),
        }

    def latest_candles(self) -> dict[str, str]:
        """Parameters of the page's own request: the most recent candles."""
        return {"instrument": self._instrument, "timeframe": TIMEFRAME}
