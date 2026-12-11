"""The markup changes of one timeframe: the vocabulary of `plans/briefs/T-I7-03-vocabulary.md`.

Each change describes itself as the record of the vocabulary: `change` is its name, prices are decimal strings
with the digits of the candle, minutes are `YYYY-MM-DDTHH:MM` UTC.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import ClassVar

from domain.market_structure.values import MINUTE_FORMAT, EraseKind, Side, TrendDirection


class MarkupChange(ABC):
    """One change of the markup of a timeframe."""

    name: ClassVar[str]

    @abstractmethod
    def describe(self) -> Mapping[str, str]:
        """Return the change as the record of the vocabulary, `change` holding its name."""

    @staticmethod
    def _minute(value: datetime) -> str:
        return value.strftime(MINUTE_FORMAT)


@dataclass(frozen=True)
class LevelFixed(MarkupChange):
    """An extremum was fixed as a level (MS-9, MS-10); `minute` is the minute of the extremum."""

    name: ClassVar[str] = "level_fixed"
    side: Side
    price: Decimal
    minute: datetime

    def describe(self) -> Mapping[str, str]:
        """Return the vocabulary record."""
        return {
            "change": self.name,
            "side": self.side.value,
            "price": str(self.price),
            "minute": self._minute(self.minute),
        }


@dataclass(frozen=True)
class LevelErased(MarkupChange):
    """A live level was erased (MS-7, MS-8); `minute` is the minute of the level."""

    name: ClassVar[str] = "level_erased"
    side: Side
    price: Decimal
    minute: datetime
    kind: EraseKind

    def describe(self) -> Mapping[str, str]:
        """Return the vocabulary record."""
        return {
            "change": self.name,
            "side": self.side.value,
            "price": str(self.price),
            "minute": self._minute(self.minute),
            "kind": self.kind.value,
        }


@dataclass(frozen=True)
class EraseKindChanged(MarkupChange):
    """A level erased by a touch was crossed later (MS-8); `minute` is the minute of the level."""

    name: ClassVar[str] = "erase_kind_changed"
    side: Side
    price: Decimal
    minute: datetime
    kind: EraseKind = EraseKind.CROSS

    def describe(self) -> Mapping[str, str]:
        """Return the vocabulary record."""
        return {
            "change": self.name,
            "side": self.side.value,
            "price": str(self.price),
            "minute": self._minute(self.minute),
            "kind": self.kind.value,
        }


@dataclass(frozen=True)
class TrendSet(MarkupChange):
    """The first trend of the timeframe was set (MS-12)."""

    name: ClassVar[str] = "trend_set"
    direction: TrendDirection

    def describe(self) -> Mapping[str, str]:
        """Return the vocabulary record."""
        return {"change": self.name, "direction": self.direction.value}


@dataclass(frozen=True)
class TrendBreak(MarkupChange):
    """The trend broke (MS-16); `direction` is the new one."""

    name: ClassVar[str] = "trend_break"
    direction: TrendDirection

    def describe(self) -> Mapping[str, str]:
        """Return the vocabulary record."""
        return {"change": self.name, "direction": self.direction.value}


@dataclass(frozen=True)
class ExternalMoved(MarkupChange):
    """The external liquidity was placed or moved (MS-12, MS-13, MS-15, MS-16)."""

    name: ClassVar[str] = "external_moved"
    price: Decimal
    minute: datetime

    def describe(self) -> Mapping[str, str]:
        """Return the vocabulary record."""
        return {"change": self.name, "price": str(self.price), "minute": self._minute(self.minute)}


@dataclass(frozen=True)
class InternalFixed(MarkupChange):
    """An internal liquidity was fixed (MS-12, MS-15, MS-16)."""

    name: ClassVar[str] = "internal_fixed"
    price: Decimal
    minute: datetime

    def describe(self) -> Mapping[str, str]:
        """Return the vocabulary record."""
        return {"change": self.name, "price": str(self.price), "minute": self._minute(self.minute)}


@dataclass(frozen=True)
class CandidateMoved(MarkupChange):
    """The candidate for the internal liquidity appeared or moved (MS-14)."""

    name: ClassVar[str] = "candidate_moved"
    price: Decimal
    minute: datetime

    def describe(self) -> Mapping[str, str]:
        """Return the vocabulary record."""
        return {"change": self.name, "price": str(self.price), "minute": self._minute(self.minute)}


@dataclass(frozen=True)
class CandidateReset(MarkupChange):
    """The candidate disappeared: it became the internal liquidity or the trend broke (MS-15, MS-16)."""

    name: ClassVar[str] = "candidate_reset"

    def describe(self) -> Mapping[str, str]:
        """Return the vocabulary record."""
        return {"change": self.name}


@dataclass(frozen=True)
class PairOpened(MarkupChange):
    """An internal liquidity opened its pair (MS-17)."""

    name: ClassVar[str] = "pair_opened"
    internal: Decimal
    internal_minute: datetime

    def describe(self) -> Mapping[str, str]:
        """Return the vocabulary record."""
        return {
            "change": self.name,
            "internal": str(self.internal),
            "internal_minute": self._minute(self.internal_minute),
        }


@dataclass(frozen=True)
class PairClosed(MarkupChange):
    """A pair got its final external (MS-17, MS-18)."""

    name: ClassVar[str] = "pair_closed"
    internal: Decimal
    external: Decimal
    internal_minute: datetime
    external_minute: datetime

    def describe(self) -> Mapping[str, str]:
        """Return the vocabulary record."""
        return {
            "change": self.name,
            "internal": str(self.internal),
            "external": str(self.external),
            "internal_minute": self._minute(self.internal_minute),
            "external_minute": self._minute(self.external_minute),
        }
