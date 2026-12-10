"""The current, not yet fixed extremum of one timeframe (MS-9, MS-11)."""

from __future__ import annotations

from decimal import Decimal

from domain.market_structure.values import Extremum, PricePoint, Side


class ExtremumTracker:
    """Follows the current extremum and says when a rollback by the threshold fixes it.

    The first price becomes the current extremum of a high, searched upwards (as the prototype does, MS-24).
    Searching up, a price at or above the extremum moves it, also to a later minute at the same price; a price
    below it by the threshold or more fixes it and starts the search down from that price. Mirrored downwards.
    A price that came back less than the threshold changes nothing, so moves inside a candle are no rollback
    (MS-11): the current high only rises.
    """

    def __init__(self) -> None:
        """Start without an extremum."""
        self._current: Extremum | None = None

    def advance(self, point: PricePoint, threshold: Decimal) -> Extremum | None:
        """Take one new price; return the extremum it fixed, `None` when it fixed nothing."""
        current = self._current
        if current is None:
            self._current = Extremum(Side.HIGH, point)
            return None
        side = current.side
        if side.reaches(point.price, current.point.price):
            self._current = Extremum(side, point)
            return None
        if side.distance_back(current.point.price, point.price) >= threshold:
            self._current = Extremum(side.opposite, point)
            return current
        return None

    def current_of(self, side: Side) -> PricePoint | None:
        """Return the current extremum when it is searched on `side`, otherwise `None`."""
        if self._current is None or self._current.side is not side:
            return None
        return self._current.point
