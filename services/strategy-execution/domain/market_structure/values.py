"""Small value objects of the market structure: sides, directions, kinds of erasing, price points."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from domain.market_structure.errors import InvalidMarkupInputError

MINUTE_FORMAT = "%Y-%m-%dT%H:%M"


class Side(StrEnum):
    """Side of a level: a swing high or a swing low."""

    HIGH = "high"
    LOW = "low"

    @property
    def opposite(self) -> Side:
        """The other side."""
        return Side.LOW if self is Side.HIGH else Side.HIGH

    def reaches(self, price: Decimal, level: Decimal) -> bool:
        """Whether `price` is at `level` or beyond it on this side (a high: at or above)."""
        return price >= level if self is Side.HIGH else price <= level

    def is_beyond(self, price: Decimal, level: Decimal) -> bool:
        """Whether `price` is strictly beyond `level` on this side (a high: above)."""
        return price > level if self is Side.HIGH else price < level

    def distance_back(self, extremum: Decimal, price: Decimal) -> Decimal:
        """How far `price` has come back from an extremum of this side (positive when it came back)."""
        return extremum - price if self is Side.HIGH else price - extremum


class TrendDirection(StrEnum):
    """Direction of a trend."""

    UP = "up"
    DOWN = "down"

    @property
    def opposite(self) -> TrendDirection:
        """The other direction."""
        return TrendDirection.DOWN if self is TrendDirection.UP else TrendDirection.UP

    @property
    def extreme_side(self) -> Side:
        """The side on which the trend makes its extremes (a down trend: lows)."""
        return Side.HIGH if self is TrendDirection.UP else Side.LOW

    @classmethod
    def set_by_erasing(cls, side: Side) -> TrendDirection:
        """Return the trend that the erasing of a level of `side` sets (MS-12: a low erased -> down)."""
        return cls.DOWN if side is Side.LOW else cls.UP


class EraseKind(StrEnum):
    """How a level was erased (MS-8)."""

    TOUCH = "touch"
    CROSS = "cross"


@dataclass(frozen=True)
class PricePoint:
    """A price together with the minute (M1 `open_time`) it was reached in."""

    price: Decimal
    minute: datetime

    def __post_init__(self) -> None:
        """Reject a minute without a time zone."""
        if self.minute.tzinfo is None:
            raise InvalidMarkupInputError("a minute must be timezone-aware (UTC)")

    @property
    def minute_text(self) -> str:
        """The minute as `YYYY-MM-DDTHH:MM`."""
        return self.minute.strftime(MINUTE_FORMAT)


@dataclass(frozen=True)
class Extremum:
    """A swing price of one side: the current extremum or a fixed one."""

    side: Side
    point: PricePoint
