"""Port: ordered candle versions of the streams a run reads."""

from __future__ import annotations

from abc import ABC, abstractmethod

from domain.candle import Candle


class CandleSource(ABC):
    """Delivers the candles of the run's keys in the order of the topic, each at most once.

    Closed candles always; `candle.updated` versions only to a strategy that declared them.
    """

    @abstractmethod
    def poll(self, timeout_s: float) -> Candle | None:
        """Return the next candle version, or None when nothing arrived within the timeout."""

    @abstractmethod
    def acknowledge(self) -> None:
        """Confirm that the candle returned last was fully processed."""

    @abstractmethod
    def has_partition_assignment(self) -> bool:
        """Tell whether the source is positioned and will see every candle published from now on."""

    @abstractmethod
    def close(self) -> None:
        """Release the resources of the source."""
