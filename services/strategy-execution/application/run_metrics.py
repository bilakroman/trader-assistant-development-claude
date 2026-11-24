"""Port: everything a run process counts."""

from __future__ import annotations

from application.candle_metrics import CandleMetrics
from application.event_metrics import EventMetrics


class RunMetrics(EventMetrics, CandleMetrics):
    """Counters of a run process: published events and processed candles."""
