"""The markup of one timeframe: a candle version in, the ordered changes of the vocabulary out."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from domain.candle import Candle
from domain.market_structure.candle_extension import CandleExtension
from domain.market_structure.changes import MarkupChange
from domain.market_structure.errors import InvalidMarkupInputError
from domain.market_structure.extremum_tracker import ExtremumTracker
from domain.market_structure.level import StoredLevel
from domain.market_structure.level_book import LevelBook
from domain.market_structure.liquidity import Liquidity, LiquidityState
from domain.market_structure.pairs import Internal, Pair
from domain.market_structure.threshold import ReversalThreshold
from domain.market_structure.values import PricePoint, Side, TrendDirection
from domain.timeframe import Timeframe


@dataclass(frozen=True)
class ForgottenStorage:
    """What left the storage of a timeframe: its levels and the internals of its dropped closed pairs."""

    levels: tuple[StoredLevel, ...]
    internals: tuple[Internal, ...]


@dataclass(frozen=True)
class MarkupState:
    """What a timeframe keeps: its levels with their marks and its liquidity (`None` before a trend)."""

    timeframe: Timeframe
    levels: tuple[StoredLevel, ...]
    liquidity: LiquidityState | None


class TimeframeMarkup:
    """The market structure of one timeframe (MS-5 .. MS-18), independent of the other timeframes (MS-3).

    Each new price of a version is processed in turn: erasing (MS-7, MS-8), the current extremum and its
    fixing (MS-9, MS-10), then the liquidity and the trend (MS-12 .. MS-18). Nothing is processed while the
    threshold is not ready (MS-22); a version older than the current candle gives nothing (MS-6).
    """

    def __init__(self, timeframe: Timeframe, threshold: ReversalThreshold) -> None:
        """Mark `timeframe` with the reversal `threshold`."""
        self._timeframe = timeframe
        self._threshold = threshold
        self._extension = CandleExtension()
        self._levels = LevelBook()
        self._extremum = ExtremumTracker()
        self._liquidity = Liquidity()

    @property
    def timeframe(self) -> Timeframe:
        """The marked timeframe."""
        return self._timeframe

    def on_version(self, candle: Candle, minute: datetime) -> tuple[MarkupChange, ...]:
        """Take one version of this timeframe produced in `minute` (M1 `open_time`); return the changes."""
        if candle.timeframe != self._timeframe:
            raise InvalidMarkupInputError(
                f"a {candle.timeframe} candle given to the {self._timeframe} markup"
            )
        if minute.tzinfo is None:
            raise InvalidMarkupInputError("the minute of a version must be timezone-aware (UTC)")
        if self._extension.is_outdated(candle):
            return ()
        self._threshold.observe(candle)
        prices = self._extension.new_prices(candle)
        threshold = self._threshold.value()
        if threshold is None:
            return ()
        changes: list[MarkupChange] = []
        for price in prices:
            changes.extend(self._on_price(PricePoint(price, minute), threshold))
        return tuple(changes)

    def trend(self) -> TrendDirection | None:
        """Return the current trend; `None` before the first one (MS-19)."""
        state = self._liquidity.state()
        return None if state is None else state.trend

    def closed_pairs(self) -> tuple[Pair, ...]:
        """Return the kept closed pairs, oldest first (MS-18)."""
        return self._liquidity.closed_pairs()

    def earliest_minute_of_last_pairs(self, count: int) -> datetime | None:
        """Return the earliest minute of the last `count` closed pairs; `None` when fewer are closed."""
        return self._liquidity.earliest_minute_of_last_pairs(count)

    def live_levels(self, side: Side) -> tuple[StoredLevel, ...]:
        """Return the live levels of `side`, nearest to price first."""
        return self._levels.live_levels(side)

    def forget_before(self, boundary: datetime) -> ForgottenStorage:
        """Drop the levels and closed pairs earlier than `boundary` (MS-27); return what was dropped."""
        internals = self._liquidity.forget_before(boundary)
        return ForgottenStorage(self._levels.forget_before(boundary), internals)

    def state(self) -> MarkupState:
        """Return what the timeframe keeps now."""
        return MarkupState(self._timeframe, self._levels.stored_levels(), self._liquidity.state())

    def _on_price(self, point: PricePoint, threshold: Decimal) -> list[MarkupChange]:
        erasing = self._levels.erase(point.price, point.minute)
        changes = list(erasing.changes)
        fixed = self._extremum.advance(point, threshold)
        if fixed is not None:
            changes.append(self._levels.fix(fixed))
        if self._liquidity.is_started():
            changes.extend(self._liquidity.on_price(point, erasing.erased_sides))
        elif erasing.erased_sides:
            direction = TrendDirection.set_by_erasing(erasing.erased_sides[0])
            origin = self._move_origin(direction.extreme_side.opposite)
            changes.extend(self._liquidity.start(direction, point, origin))
        return changes

    def _move_origin(self, side: Side) -> PricePoint | None:
        """Return the extremum of `side` the current move started from: the current or the last fixed."""
        current = self._extremum.current_of(side)
        return current if current is not None else self._levels.last_fixed(side)
