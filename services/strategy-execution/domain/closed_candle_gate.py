"""Idempotent admission of closed candles."""

from __future__ import annotations

from domain.candle import Candle


class ClosedCandleGate:
    """Lets a closed candle through once and only if its sequence is new (contracts/streams.md, rule 5).

    `candle.updated` versions advance the remembered sequence but are never admitted.
    """

    def __init__(self) -> None:
        """Start with nothing seen."""
        self._last_sequence = 0

    def admit(self, candle: Candle) -> bool:
        """Return True when the candle is a closed candle that was not applied before."""
        if candle.sequence <= self._last_sequence:
            return False
        self._last_sequence = candle.sequence
        return candle.is_closed
