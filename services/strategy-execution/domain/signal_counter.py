"""Counting of closed main candles for strategies that signal every n-th candle."""

from __future__ import annotations

from domain.errors import InvalidStrategyConfigurationError


class SignalCounter:
    """Counts the candles since the run started and tells when the n-th is a multiple of the interval."""

    def __init__(self, interval: int) -> None:
        """Create the counter; `interval` is the number of candles between two signals."""
        if interval < 1:
            raise InvalidStrategyConfigurationError(f"interval must be at least 1, got {interval}")
        self._interval = interval
        self._count = 0

    def advance(self) -> int | None:
        """Count one candle; return the number of the signal (n / interval) when one is due, else None."""
        self._count += 1
        if self._count % self._interval != 0:
            return None
        return self._count // self._interval
