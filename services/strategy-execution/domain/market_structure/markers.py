"""Marker events of the chart from the changes of one timeframe (MS-38 .. MS-42)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from domain.market_structure.changes import (
    CandidateMoved,
    CandidateReset,
    EraseKindChanged,
    ExternalMoved,
    InternalFixed,
    LevelErased,
    LevelFixed,
    MarkupChange,
    TrendBreak,
    TrendSet,
)
from domain.market_structure.errors import MarketStructureError
from domain.market_structure.level import StoredLevel
from domain.market_structure.marker_appearance import MarkerAppearance
from domain.market_structure.pairs import Internal
from domain.market_structure.timeframe_markup import MarkupState
from domain.market_structure.values import EraseKind, Side, TrendDirection
from domain.timeframe import Timeframe

ID_MINUTE_FORMAT = "%Y%m%dT%H%M"


class MarkerAction(StrEnum):
    """What a marker event does to the marker of its id (`details.marker_action`)."""

    CREATE = "create"
    UPDATE = "update"
    HIDE = "hide"


@dataclass(frozen=True)
class MarkerEvent:
    """One marker event: id, action, timeframe, minute (`event_time`), text; a create has an appearance."""

    marker_id: str
    action: MarkerAction
    timeframe: Timeframe
    minute: datetime
    text: str
    appearance: MarkerAppearance | None = None


class MarkerNames:
    """The ids and texts of the markers of one timeframe.

    Ids are `<TF>:<kind>:<YYYYMMDDTHHMM>:<role>`; texts are short and name the timeframe.
    """

    def __init__(self, timeframe: Timeframe) -> None:
        """Name the markers of `timeframe`."""
        self._timeframe = timeframe

    def marker_id(self, kind: str, minute: datetime, role: str) -> str:
        """Return the id of a marker of `kind` at `minute` with its `role` (side or trend direction)."""
        return f"{self._timeframe.value}:{kind}:{minute.strftime(ID_MINUTE_FORMAT)}:{role}"

    def level(self, side: Side, erase_kind: EraseKind | None) -> str:
        """`H1 high`, or `H1 high touched` / `H1 high crossed` once erased."""
        text = f"{self._timeframe.value} {side.value}"
        if erase_kind is None:
            return text
        return f"{text} {'touched' if erase_kind is EraseKind.TOUCH else 'crossed'}"

    def trend(self, direction: TrendDirection) -> str:
        """`H1 trend down`."""
        return f"{self._timeframe.value} trend {direction.value}"

    def trend_break(self) -> str:
        """`trend break H1`."""
        return f"trend break {self._timeframe.value}"

    def external(self) -> str:
        """`H1 ext liq`."""
        return f"{self._timeframe.value} ext liq"

    def internal(self) -> str:
        """`H1 int liq`."""
        return f"{self._timeframe.value} int liq"

    def candidate(self) -> str:
        """`H1 candidate`."""
        return f"{self._timeframe.value} candidate"


class MarkerTranslator:
    """Turns the changes of one timeframe into marker events and remembers the ids of the moving markers.

    A level is created at the minute of its extremum; its erasing and touch -> cross update the same id at the
    minute of the version. A moving external creates a new marker at its new minute; its old marker is hidden,
    unless a candidate was formed after the old external (then it stays until it leaves the storage); a
    moving candidate hides its old id first (no events when the id does not change). An internal, the first
    trend and a trend break are created. Pairs have no markers.
    """

    LEVEL = "level"
    EXTERNAL = "ext"
    INTERNAL = "int"
    CANDIDATE = "cand"
    TREND = "trend"
    BREAK = "break"

    def __init__(self, timeframe: Timeframe) -> None:
        """Translate the changes of `timeframe`."""
        self._timeframe = timeframe
        self._names = MarkerNames(timeframe)
        self._direction: TrendDirection | None = None
        self._external_id: str | None = None
        self._external_minute: datetime | None = None
        self._former_externals: dict[str, datetime] = {}
        self._candidate_id: str | None = None
        self._candidate_after_external = False

    def translate(self, changes: Iterable[MarkupChange], minute: datetime) -> tuple[MarkerEvent, ...]:
        """Return the marker events of the changes of one version produced in `minute`, in order."""
        events: list[MarkerEvent] = []
        for change in changes:
            events.extend(self._events_of(change, minute))
        return tuple(events)

    def hidden(self, levels: Iterable[StoredLevel], minute: datetime) -> tuple[MarkerEvent, ...]:
        """`hide` of the markers of levels that left the storage, at `minute` (MS-41)."""
        return tuple(
            self._event(
                self._names.marker_id(self.LEVEL, level.minute, level.side.value),
                MarkerAction.HIDE,
                minute,
                self._names.level(level.side, level.erase_kind),
            )
            for level in levels
        )

    def hidden_internals(self, internals: Iterable[Internal], minute: datetime) -> tuple[MarkerEvent, ...]:
        """`hide` of the `int` markers of the pairs that left the storage, at `minute` (MS-41)."""
        return tuple(
            self._event(
                self._names.marker_id(self.INTERNAL, internal.point.minute, internal.direction.value),
                MarkerAction.HIDE,
                minute,
                self._names.internal(),
            )
            for internal in internals
        )

    def hidden_externals(self, boundary: datetime, minute: datetime) -> tuple[MarkerEvent, ...]:
        """`hide` of the former `ext` markers placed before the storage `boundary`, at `minute` (MS-41).

        A moved external keeps its old marker; only the former ones that fall out of the storage are hidden.
        """
        left = sorted(
            (place, marker_id) for marker_id, place in self._former_externals.items() if place < boundary
        )
        for _, marker_id in left:
            del self._former_externals[marker_id]
        return tuple(
            self._event(marker_id, MarkerAction.HIDE, minute, self._names.external()) for _, marker_id in left
        )

    def snapshot(self, state: MarkupState) -> tuple[MarkerEvent, ...]:
        """Return `create` of everything kept, each at the minute of its place, ordered by minute (MS-26)."""
        events = [self._create_level(level.minute, level.side, level.erase_kind) for level in state.levels]
        liquidity = state.liquidity
        if liquidity is not None:
            role = liquidity.trend.value
            events.append(self._create_trend(liquidity.trend_since, liquidity.trend))
            events.extend(
                self._create_internal(internal.point.minute, internal.direction)
                for internal in liquidity.internals
            )
            events.append(self._create_external(liquidity.external.minute, liquidity.trend, role))
            if liquidity.candidate is not None:
                events.append(self._create_candidate(liquidity.candidate.minute, liquidity.trend, role))
        return tuple(sorted(events, key=lambda event: (event.minute, event.marker_id)))

    def _events_of(self, change: MarkupChange, minute: datetime) -> list[MarkerEvent]:
        names = self._names
        match change:
            case LevelFixed(side=side, minute=level_minute):
                return [self._create_level(level_minute, side, None)]
            case (
                LevelErased(side=side, minute=level_minute, kind=kind)
                | EraseKindChanged(side=side, minute=level_minute, kind=kind)
            ):
                level_id = names.marker_id(self.LEVEL, level_minute, side.value)
                return [self._event(level_id, MarkerAction.UPDATE, minute, names.level(side, kind))]
            case TrendSet(direction=direction):
                self._direction = direction
                self._candidate_after_external = False
                return [self._create_trend(minute, direction)]
            case TrendBreak(direction=direction):
                self._direction = direction
                look = MarkerAppearance.trend()
                return [self._create(self.BREAK, minute, direction.value, names.trend_break(), look)]
            case ExternalMoved(minute=place):
                return self._move_external(place, minute)
            case InternalFixed(minute=place):
                return [self._create_internal(place, self._current_direction())]
            case CandidateMoved(minute=place):
                return self._move_candidate(place, minute)
            case CandidateReset():
                return self._hide_candidate(minute)
        return []

    def _move_external(self, place: datetime, minute: datetime) -> list[MarkerEvent]:
        new_id = self._names.marker_id(self.EXTERNAL, place, self._role())
        if new_id == self._external_id:
            return []
        events = self._retire_external(minute)
        self._former_externals.pop(new_id, None)
        self._external_id = new_id
        self._external_minute = place
        self._candidate_after_external = False
        events.append(self._create_external(place, self._current_direction(), self._role()))
        return events

    def _retire_external(self, minute: datetime) -> list[MarkerEvent]:
        """Keep the old `ext` marker when a candidate was formed after it, else hide it (plain renewal)."""
        if self._external_id is None or self._external_minute is None:
            return []
        if self._candidate_after_external:
            self._former_externals[self._external_id] = self._external_minute
            return []
        return [self._event(self._external_id, MarkerAction.HIDE, minute, self._names.external())]

    def _move_candidate(self, place: datetime, minute: datetime) -> list[MarkerEvent]:
        new_id = self._names.marker_id(self.CANDIDATE, place, self._role())
        if new_id == self._candidate_id:
            return []
        events = self._hide_candidate(minute)
        self._candidate_id = new_id
        self._candidate_after_external = True
        events.append(self._create_candidate(place, self._current_direction(), self._role()))
        return events

    def _hide_candidate(self, minute: datetime) -> list[MarkerEvent]:
        if self._candidate_id is None:
            return []
        event = self._event(self._candidate_id, MarkerAction.HIDE, minute, self._names.candidate())
        self._candidate_id = None
        return [event]

    def _role(self) -> str:
        return "" if self._direction is None else self._direction.value

    def _current_direction(self) -> TrendDirection:
        if self._direction is None:
            raise MarketStructureError("a liquidity marker needs a trend")
        return self._direction

    def _create_level(self, place: datetime, side: Side, erase_kind: EraseKind | None) -> MarkerEvent:
        text = self._names.level(side, erase_kind)
        return self._create(self.LEVEL, place, side.value, text, MarkerAppearance.level(side))

    def _create_trend(self, place: datetime, direction: TrendDirection) -> MarkerEvent:
        text = self._names.trend(direction)
        return self._create(self.TREND, place, direction.value, text, MarkerAppearance.trend())

    def _create_external(self, place: datetime, trend: TrendDirection, role: str) -> MarkerEvent:
        look = MarkerAppearance.liquidity(trend.extreme_side)
        return self._create(self.EXTERNAL, place, role, self._names.external(), look)

    def _create_internal(self, place: datetime, trend: TrendDirection) -> MarkerEvent:
        look = MarkerAppearance.liquidity(trend.extreme_side.opposite)
        return self._create(self.INTERNAL, place, trend.value, self._names.internal(), look)

    def _create_candidate(self, place: datetime, trend: TrendDirection, role: str) -> MarkerEvent:
        look = MarkerAppearance.liquidity(trend.extreme_side.opposite)
        return self._create(self.CANDIDATE, place, role, self._names.candidate(), look)

    def _create(
        self, kind: str, place: datetime, role: str, text: str, look: MarkerAppearance
    ) -> MarkerEvent:
        marker_id = self._names.marker_id(kind, place, role)
        return MarkerEvent(marker_id, MarkerAction.CREATE, self._timeframe, place, text, look)

    def _event(self, marker_id: str, action: MarkerAction, minute: datetime, text: str) -> MarkerEvent:
        return MarkerEvent(marker_id, action, self._timeframe, minute, text)
