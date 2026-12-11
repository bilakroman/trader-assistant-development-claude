"""Pairs of internal and external liquidity, stored explicitly (MS-17, MS-18)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from domain.market_structure.changes import PairClosed, PairOpened
from domain.market_structure.errors import MarketStructureError
from domain.market_structure.values import PricePoint, TrendDirection


@dataclass(frozen=True)
class Internal:
    """An internal liquidity and the direction of the trend it is the internal of."""

    point: PricePoint
    direction: TrendDirection


@dataclass(frozen=True)
class Pair:
    """A closed pair: an internal liquidity and the final external formed after it."""

    internal: Internal
    external: PricePoint

    @property
    def earliest_minute(self) -> datetime:
        """The minute of the earlier of its two points."""
        return min(self.internal.point.minute, self.external.minute)


class PairBook:
    """The open pair (an internal waiting for its final external) and the closed pairs, oldest first."""

    def __init__(self) -> None:
        """Start without pairs."""
        self._open: Internal | None = None
        self._closed: list[Pair] = []

    def open(self, internal: Internal) -> PairOpened:
        """Open the pair of a new internal liquidity."""
        self._open = internal
        return PairOpened(internal.point.price, internal.point.minute)

    def close(self, external: PricePoint) -> PairClosed | None:
        """Close the open pair with its final external; `None` when no pair is open."""
        internal = self._open
        if internal is None:
            return None
        self._open = None
        self._closed.append(Pair(internal, external))
        return PairClosed(internal.point.price, external.price, internal.point.minute, external.minute)

    def closed_pairs(self) -> tuple[Pair, ...]:
        """Return the kept closed pairs, oldest first."""
        return tuple(self._closed)

    def internals(self) -> tuple[Internal, ...]:
        """Return the internals of the kept pairs, closed and open, oldest first."""
        internals = [pair.internal for pair in self._closed]
        if self._open is not None:
            internals.append(self._open)
        return tuple(internals)

    def earliest_minute_of_last(self, count: int) -> datetime | None:
        """Return the earliest minute of the last `count` closed pairs; `None` when fewer pairs are closed."""
        if count < 1:
            raise MarketStructureError(f"a count of pairs must be at least 1, got {count}")
        if len(self._closed) < count:
            return None
        return min(pair.earliest_minute for pair in self._closed[-count:])

    def forget_before(self, boundary: datetime) -> tuple[Internal, ...]:
        """Drop the closed pairs whose internal is earlier than `boundary` (MS-27); return their internals."""
        dropped = tuple(pair.internal for pair in self._closed if pair.internal.point.minute < boundary)
        self._closed = [pair for pair in self._closed if pair.internal.point.minute >= boundary]
        return dropped
