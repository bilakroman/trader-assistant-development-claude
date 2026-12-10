"""A level: a fixed swing high or low and how it was erased."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from domain.market_structure.changes import EraseKindChanged, LevelErased, LevelFixed
from domain.market_structure.values import EraseKind, Extremum, PricePoint, Side


@dataclass(frozen=True)
class StoredLevel:
    """What is kept of a level: its side, price, minute of the extremum and its mark (`None` while live)."""

    side: Side
    price: Decimal
    minute: datetime
    erase_kind: EraseKind | None


class Level:
    """A fixed extremum (MS-10); an entity whose identity is its side and the minute of its extremum.

    It keeps the older levels its move erased (`absorbed`) and, once erased, the kind of the erasing (MS-8).
    """

    __slots__ = ("_absorbed", "_erase_kind", "_erased_at", "_extremum")

    def __init__(self, extremum: Extremum, absorbed: tuple[Level, ...]) -> None:
        """Fix `extremum` as a level that erased `absorbed` on its way."""
        self._extremum = extremum
        self._absorbed = absorbed
        self._erase_kind: EraseKind | None = None
        self._erased_at: datetime | None = None

    @property
    def side(self) -> Side:
        """High or low."""
        return self._extremum.side

    @property
    def point(self) -> PricePoint:
        """Price and minute of the extremum."""
        return self._extremum.point

    @property
    def absorbed(self) -> tuple[Level, ...]:
        """The older levels of the same side that the move to this extremum erased."""
        return self._absorbed

    @property
    def erased_at(self) -> datetime | None:
        """Minute of the erasing; `None` while the level is live."""
        return self._erased_at

    def fixed(self) -> LevelFixed:
        """Return the change that announces this level."""
        return LevelFixed(self.side, self.point.price, self.point.minute)

    def is_reached_by(self, price: Decimal) -> bool:
        """Whether `price` reaches the level: at it or beyond it (MS-7, no tolerance)."""
        return self.side.reaches(price, self.point.price)

    def erase(self, price: Decimal, minute: datetime) -> LevelErased:
        """Erase the level by `price` at `minute`: a touch exactly at the level, otherwise a cross."""
        self._erased_at = minute
        self._erase_kind = EraseKind.TOUCH if price == self.point.price else EraseKind.CROSS
        return LevelErased(self.side, self.point.price, self.point.minute, self._erase_kind)

    def is_touched(self) -> bool:
        """Whether the level was erased by a touch (its mark may still turn into a cross)."""
        return self._erase_kind is EraseKind.TOUCH

    def cross_if_beyond(self, price: Decimal) -> EraseKindChanged | None:
        """Turn a touch into a cross when `price` went beyond the level (MS-8); `None` if unchanged."""
        if not self.is_touched() or not self.side.is_beyond(price, self.point.price):
            return None
        self._erase_kind = EraseKind.CROSS
        return EraseKindChanged(self.side, self.point.price, self.point.minute)

    def is_before(self, boundary: datetime) -> bool:
        """Whether the extremum of the level is earlier than `boundary`."""
        return self.point.minute < boundary

    def forget_absorbed_before(self, boundary: datetime) -> None:
        """Drop the absorbed levels whose extremum is earlier than `boundary` (storage, MS-27)."""
        self._absorbed = tuple(level for level in self._absorbed if not level.is_before(boundary))

    def stored(self) -> StoredLevel:
        """Return the kept view of the level."""
        return StoredLevel(self.side, self.point.price, self.point.minute, self._erase_kind)
