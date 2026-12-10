"""Trend, external and internal liquidity, the candidate and the pairs of one timeframe (MS-12 .. MS-18)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from domain.market_structure.changes import (
    CandidateMoved,
    CandidateReset,
    ExternalMoved,
    InternalFixed,
    MarkupChange,
    TrendBreak,
    TrendSet,
)
from domain.market_structure.errors import MarketStructureError
from domain.market_structure.pairs import Internal, Pair, PairBook
from domain.market_structure.values import PricePoint, Side, TrendDirection


@dataclass(frozen=True)
class LiquidityState:
    """What the liquidity keeps: the trend and since when, the current points, the internals."""

    trend: TrendDirection
    trend_since: datetime
    external: PricePoint
    candidate: PricePoint | None
    internals: tuple[Internal, ...]


class Liquidity:
    """The liquidity block of one timeframe; it knows nothing until the first trend is set.

    Described for a down trend, mirrored for an up trend. Order of the changes of one price: a trend break
    (MS-16, then nothing else at that price), otherwise the fixing of the internal at the external (MS-15) and
    the move of the external (MS-13), then the candidate (MS-14). The fixing of an internal emits, in this
    order: `pair_closed` of the previous pair, `internal_fixed`, `pair_opened`, `candidate_reset`, then
    `external_moved`.
    """

    def __init__(self) -> None:
        """Start without a trend."""
        self._trend: TrendDirection | None = None
        self._trend_since: datetime | None = None
        self._external: PricePoint | None = None
        self._internal: PricePoint | None = None
        self._candidate: PricePoint | None = None
        self._pairs = PairBook()

    def is_started(self) -> bool:
        """Whether the first trend is set."""
        return self._trend is not None

    def start(
        self, direction: TrendDirection, point: PricePoint, origin: PricePoint | None
    ) -> tuple[MarkupChange, ...]:
        """Set the first trend (MS-12): the external is the current price, `origin` becomes the internal.

        `origin` is the opposite extremum the move that set the trend started from; without one there is no
        internal.
        """
        if self._trend is not None:
            raise MarketStructureError("the first trend is already set")
        self._trend = direction
        self._trend_since = point.minute
        self._external = point
        changes: list[MarkupChange] = [TrendSet(direction), ExternalMoved(point.price, point.minute)]
        if origin is not None:
            changes.extend(self._fix_internal(origin, direction))
        return tuple(changes)

    def on_price(self, point: PricePoint, erased_sides: tuple[Side, ...]) -> tuple[MarkupChange, ...]:
        """Take one new price after the erasing and the extremum (MS-13 .. MS-17)."""
        trend, external = self._trend, self._external
        if trend is None or external is None:
            raise MarketStructureError("the liquidity has no trend yet")
        counter = trend.extreme_side.opposite
        if self._internal is not None and counter.is_beyond(point.price, self._internal.price):
            return self._break(trend, external, point)
        changes: list[MarkupChange] = []
        if trend.extreme_side.reaches(point.price, external.price):
            changes.extend(self._renew_extreme(trend, external, point))
        changes.extend(self._follow_rollback(counter, point, erased_sides))
        return tuple(changes)

    def closed_pairs(self) -> tuple[Pair, ...]:
        """Return the kept closed pairs, oldest first."""
        return self._pairs.closed_pairs()

    def earliest_minute_of_last_pairs(self, count: int) -> datetime | None:
        """Return the earliest minute of the last `count` closed pairs; `None` when fewer are closed."""
        return self._pairs.earliest_minute_of_last(count)

    def forget_before(self, boundary: datetime) -> tuple[Internal, ...]:
        """Drop the closed pairs that start before `boundary` (MS-27); return the internals of the dropped."""
        return self._pairs.forget_before(boundary)

    def state(self) -> LiquidityState | None:
        """Return the kept state; `None` before the first trend."""
        if self._trend is None or self._trend_since is None or self._external is None:
            return None
        return LiquidityState(
            self._trend, self._trend_since, self._external, self._candidate, self._pairs.internals()
        )

    def _renew_extreme(
        self, trend: TrendDirection, external: PricePoint, point: PricePoint
    ) -> list[MarkupChange]:
        changes: list[MarkupChange] = []
        candidate = self._candidate
        if candidate is not None:
            closed = self._pairs.close(external)
            if closed is not None:
                changes.append(closed)
            changes.extend(self._fix_internal(candidate, trend))
            self._candidate = None
            changes.append(CandidateReset())
        if point != external:
            self._external = point
            changes.append(ExternalMoved(point.price, point.minute))
        return changes

    def _follow_rollback(
        self, counter: Side, point: PricePoint, erased_sides: tuple[Side, ...]
    ) -> list[MarkupChange]:
        candidate = self._candidate
        if candidate is None:
            if counter not in erased_sides:
                return []
        elif not counter.reaches(point.price, candidate.price) or point == candidate:
            return []
        self._candidate = point
        return [CandidateMoved(point.price, point.minute)]

    def _break(
        self, trend: TrendDirection, external: PricePoint, point: PricePoint
    ) -> tuple[MarkupChange, ...]:
        new_trend = trend.opposite
        changes: list[MarkupChange] = [TrendBreak(new_trend)]
        closed = self._pairs.close(external)
        if closed is not None:
            changes.append(closed)
        changes.extend(self._fix_internal(external, new_trend))
        if self._candidate is not None:
            self._candidate = None
            changes.append(CandidateReset())
        self._trend = new_trend
        self._trend_since = point.minute
        self._external = point
        changes.append(ExternalMoved(point.price, point.minute))
        return tuple(changes)

    def _fix_internal(self, internal: PricePoint, direction: TrendDirection) -> list[MarkupChange]:
        self._internal = internal
        return [
            InternalFixed(internal.price, internal.minute),
            self._pairs.open(Internal(internal, direction)),
        ]
