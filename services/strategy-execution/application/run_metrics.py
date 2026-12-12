"""Port: everything a run process counts."""

from __future__ import annotations

from application.candle_metrics import CandleMetrics
from application.event_metrics import EventMetrics
from application.version_metrics import VersionMetrics


class RunMetrics(EventMetrics, CandleMetrics, VersionMetrics):
    """Counters of a run process: published events, processed candles and version incidents."""
