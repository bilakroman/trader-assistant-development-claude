"""The reversal threshold of a timeframe (MS-20 .. MS-22)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass
from decimal import Decimal

from domain.candle import Candle
from domain.market_structure.errors import InvalidThresholdError

DEFAULT_ATR_PERIOD = 7
DEFAULT_ATR_MULTIPLIER = Decimal("2")


class ReversalThreshold(ABC):
    """The minimum rollback that fixes an extremum, fed with every version of its timeframe."""

    @abstractmethod
    def observe(self, candle: Candle) -> None:
        """Take one candle version of the timeframe, in the order of the stream."""

    @abstractmethod
    def value(self) -> Decimal | None:
        """Return the current threshold; `None` while there are not enough candles."""


class FixedThreshold(ReversalThreshold):
    """A threshold given as a number: always ready, never changes (a markup with a fixed threshold)."""

    def __init__(self, threshold: Decimal) -> None:
        """Use `threshold`, which must be positive."""
        if threshold <= 0:
            raise InvalidThresholdError(f"a threshold must be positive, got {threshold}")
        self._threshold = threshold

    def observe(self, candle: Candle) -> None:
        """Nothing to learn from a candle."""

    def value(self) -> Decimal | None:
        """Return the fixed threshold."""
        return self._threshold


@dataclass(frozen=True)
class AtrSettings:
    """Period of the ATR and its multiplier, per timeframe (MS-21; defaults 7 and 2, CR-T-I9-09-1)."""

    period: int = DEFAULT_ATR_PERIOD
    multiplier: Decimal = DEFAULT_ATR_MULTIPLIER

    def __post_init__(self) -> None:
        """Reject a period below 1 and a multiplier that is not positive."""
        if self.period < 1:
            raise InvalidThresholdError(f"the ATR period must be at least 1, got {self.period}")
        if self.multiplier <= 0:
            raise InvalidThresholdError(f"the ATR multiplier must be positive, got {self.multiplier}")


class AtrThreshold(ReversalThreshold):
    """ATR of the last `period` closed candles of its timeframe x multiplier, updated when a new candle opens.

    A candle counts as closed when a version of a later candle arrives; its last version seen is used. The
    true range of a candle is max(high - low, |high - previous close|, |low - previous close|), and high - low
    when the previous closed candle is not known. The ATR is the simple average of the last `period` true
    ranges. A version older than the current candle is ignored (MS-6).
    """

    def __init__(self, settings: AtrSettings) -> None:
        """Start with no candles: not ready."""
        self._settings = settings
        self._closed: deque[Candle] = deque(maxlen=settings.period + 1)
        self._current: Candle | None = None
        self._threshold: Decimal | None = None

    def observe(self, candle: Candle) -> None:
        """Keep the latest version of the current candle; at a new candle, recompute from the closed ones."""
        current = self._current
        if current is not None and candle.open_time < current.open_time:
            return
        if current is not None and candle.open_time > current.open_time:
            self._closed.append(current)
            self._threshold = self._computed()
        self._current = candle

    def value(self) -> Decimal | None:
        """Return the threshold computed at the open of the current candle; `None` before enough."""
        return self._threshold

    def _computed(self) -> Decimal | None:
        period = self._settings.period
        closed = list(self._closed)
        if len(closed) < period:
            return None
        ranges = [
            self._true_range(closed[index], closed[index - 1] if index > 0 else None)
            for index in range(len(closed) - period, len(closed))
        ]
        return sum(ranges, Decimal(0)) / period * self._settings.multiplier

    @staticmethod
    def _true_range(candle: Candle, previous: Candle | None) -> Decimal:
        if previous is None:
            return candle.high - candle.low
        return max(
            candle.high - candle.low,
            abs(candle.high - previous.close),
            abs(candle.low - previous.close),
        )
