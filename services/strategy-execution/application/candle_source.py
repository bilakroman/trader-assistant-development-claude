"""Port: ordered closed candles of one stream."""

from __future__ import annotations

from abc import ABC, abstractmethod

from domain.candle import Candle


class CandleSource(ABC):
    """Delivers closed candles in order, each at most once."""

    @abstractmethod
    def poll(self, timeout_s: float) -> Candle | None:
        """Return the next closed candle, or None when nothing arrived within the timeout."""

    @abstractmethod
    def acknowledge(self) -> None:
        """Confirm that the candle returned last was fully processed."""

    @abstractmethod
    def has_partition_assignment(self) -> bool:
        """Tell whether the source is positioned and will see every candle published from now on."""

    @abstractmethod
    def close(self) -> None:
        """Release the resources of the source."""
