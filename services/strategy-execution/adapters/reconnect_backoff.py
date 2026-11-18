"""Delays between reconnection attempts."""

from __future__ import annotations

INITIAL_DELAY_S = 1.0
MAXIMUM_DELAY_S = 15.0
GROWTH_FACTOR = 2.0


class ReconnectBackoff:
    """Doubling delays from an initial value up to a maximum; starts over after a success."""

    def __init__(
        self,
        initial_s: float = INITIAL_DELAY_S,
        maximum_s: float = MAXIMUM_DELAY_S,
        factor: float = GROWTH_FACTOR,
    ) -> None:
        """Validate and keep the parameters."""
        if initial_s <= 0 or maximum_s < initial_s or factor < 1:
            raise ValueError("backoff needs 0 < initial <= maximum and factor >= 1")
        self._initial_s = initial_s
        self._maximum_s = maximum_s
        self._factor = factor
        self._next_s = initial_s

    def next_delay(self) -> float:
        """Return the delay before the next attempt and lengthen the following one."""
        delay = self._next_s
        self._next_s = min(self._next_s * self._factor, self._maximum_s)
        return delay

    def reset(self) -> None:
        """Start again from the initial delay."""
        self._next_s = self._initial_s
