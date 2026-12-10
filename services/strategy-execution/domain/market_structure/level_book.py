"""The levels of one timeframe: the stacks of live levels, the buffers of the current moves, the history."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from domain.market_structure.changes import LevelFixed, MarkupChange
from domain.market_structure.level import Level, StoredLevel
from domain.market_structure.values import Extremum, PricePoint, Side


@dataclass(frozen=True)
class Erasing:
    """What one price erased: the changes in order and the sides of the levels erased by it (in order)."""

    changes: tuple[MarkupChange, ...]
    erased_sides: tuple[Side, ...]


class LevelBook:
    """Live levels, erasing (MS-7, MS-8), fixing (MS-10) and the history of one timeframe.

    The stack of a side has its nearest level to price on top (the last element). The buffer of a side holds
    the levels of that side erased by the move towards it (highs by the move up) until an extremum of the side
    is fixed.
    """

    def __init__(self) -> None:
        """Start with no levels."""
        self._live: dict[Side, list[Level]] = {Side.HIGH: [], Side.LOW: []}
        self._erased_by_move: dict[Side, list[Level]] = {Side.HIGH: [], Side.LOW: []}
        self._touched: dict[Side, list[Level]] = {Side.HIGH: [], Side.LOW: []}
        self._last_fixed: dict[Side, PricePoint] = {}
        self._history: list[Level] = []

    def erase(self, price: Decimal, minute: datetime) -> Erasing:
        """Apply MS-7 and MS-8 to one new price.

        Touches that the price went beyond turn into crosses first (the price passed them on its way), then
        the live levels the price reaches are erased, highs before lows, nearest first.
        """
        changes: list[MarkupChange] = []
        for side in Side:
            changes.extend(self._cross_touched(side, price))
        erased: list[Side] = []
        for side in Side:
            stack = self._live[side]
            while stack and stack[-1].is_reached_by(price):
                level = stack.pop()
                changes.append(level.erase(price, minute))
                self._erased_by_move[side].append(level)
                if level.is_touched():
                    self._touched[side].append(level)
                erased.append(side)
        return Erasing(tuple(changes), tuple(erased))

    def fix(self, extremum: Extremum) -> LevelFixed:
        """Fix `extremum` (MS-10): it takes the buffer of its side, goes on its stack and into the history.

        The marks of the levels of the same side erased by a touch become final (MS-8).
        """
        side = extremum.side
        level = Level(extremum, tuple(self._erased_by_move[side]))
        self._erased_by_move[side].clear()
        self._touched[side].clear()
        self._live[side].append(level)
        self._history.append(level)
        self._last_fixed[side] = extremum.point
        return level.fixed()

    def last_fixed(self, side: Side) -> PricePoint | None:
        """Return the extremum of the level of `side` fixed last; `None` before the first one."""
        return self._last_fixed.get(side)

    def forget_before(self, boundary: datetime) -> tuple[StoredLevel, ...]:
        """Drop every level whose extremum is earlier than `boundary` (MS-27); return the dropped levels."""
        dropped = tuple(level.stored() for level in self._history if level.is_before(boundary))
        if not dropped:
            return ()
        self._history = self._kept(self._history, boundary)
        for side in Side:
            self._live[side] = self._kept(self._live[side], boundary)
            self._erased_by_move[side] = self._kept(self._erased_by_move[side], boundary)
            self._touched[side] = self._kept(self._touched[side], boundary)
        for level in self._history:
            level.forget_absorbed_before(boundary)
        return dropped

    def stored_levels(self) -> tuple[StoredLevel, ...]:
        """Every kept level, live or erased, in the order of fixing."""
        return tuple(level.stored() for level in self._history)

    def live_levels(self, side: Side) -> tuple[StoredLevel, ...]:
        """Return the live levels of `side`, nearest to price first."""
        return tuple(level.stored() for level in reversed(self._live[side]))

    def _cross_touched(self, side: Side, price: Decimal) -> list[MarkupChange]:
        changes: list[MarkupChange] = []
        still_touched: list[Level] = []
        for level in self._touched[side]:
            change = level.cross_if_beyond(price)
            if change is None:
                still_touched.append(level)
            else:
                changes.append(change)
        self._touched[side] = still_touched
        return changes

    @staticmethod
    def _kept(levels: list[Level], boundary: datetime) -> list[Level]:
        return [level for level in levels if not level.is_before(boundary)]
