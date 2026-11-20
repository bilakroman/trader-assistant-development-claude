"""Counters shared between the run processes and the supervisor."""

from __future__ import annotations

from multiprocessing.sharedctypes import Synchronized

from application.candle_metrics import TimeframeRole
from application.run_metrics import RunMetrics


class SharedRunCounters(RunMetrics):
    """Wraps shared integers: run processes increment them, the supervisor reads the totals."""

    def __init__(self, events: Synchronized[int], candles: dict[TimeframeRole, Synchronized[int]]) -> None:
        """Wrap the shared integers (created from the same `multiprocessing` context as the processes)."""
        self._events = events
        self._candles = dict(candles)

    def event_published(self) -> None:
        """Count one published event."""
        self._increment(self._events)

    def candle_processed(self, role: TimeframeRole) -> None:
        """Count one closed candle of the given role."""
        self._increment(self._candles[role])

    def events_total(self) -> int:
        """Events published by all runs since the supervisor started."""
        return int(self._events.value)

    def candles_total(self, role: TimeframeRole) -> int:
        """Candles of the given role processed by all runs since the supervisor started."""
        return int(self._candles[role].value)

    @staticmethod
    def _increment(counter: Synchronized[int]) -> None:
        with counter.get_lock():
            counter.value += 1
