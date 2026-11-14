"""The run entity and the events it owns."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from types import MappingProxyType

from domain.errors import InvalidRunTransitionError
from domain.event_draft import EventContent, EventDetails, EventDraft, EventType


class RunState(Enum):
    """Life cycle of a run, as the supervisor sees it."""

    CREATED = "created"
    RUNNING = "running"
    STOPPED = "stopped"
    FAILED = "failed"


@dataclass(frozen=True)
class StrategyEvent:
    """An event of a run: a draft plus the identifiers the run assigned. Immutable."""

    event_id: uuid.UUID
    run_id: uuid.UUID
    strategy_id: str
    sequence: int
    type: EventType
    event_time: datetime
    content: EventContent
    details: EventDetails


class Run:
    """One execution of a strategy on one stream; assigns the identity of its events."""

    def __init__(
        self,
        run_id: uuid.UUID,
        strategy_id: str,
        instrument: str,
        timeframe: str,
        parameters: Mapping[str, str],
    ) -> None:
        """Create a run in state CREATED."""
        self._run_id = run_id
        self._strategy_id = strategy_id
        self._instrument = instrument
        self._timeframe = timeframe
        self._parameters = dict(parameters)
        self._state = RunState.CREATED
        self._last_sequence = 0

    @property
    def run_id(self) -> uuid.UUID:
        """Identifier of the run."""
        return self._run_id

    @property
    def strategy_id(self) -> str:
        """Identifier of the strategy that runs."""
        return self._strategy_id

    @property
    def instrument(self) -> str:
        """Instrument of the consumed stream."""
        return self._instrument

    @property
    def timeframe(self) -> str:
        """Timeframe of the consumed stream."""
        return self._timeframe

    @property
    def parameters(self) -> Mapping[str, str]:
        """Read-only strategy parameters."""
        return MappingProxyType(self._parameters)

    @property
    def state(self) -> RunState:
        """Current life-cycle state."""
        return self._state

    def start(self) -> None:
        """Move CREATED -> RUNNING."""
        self._require(RunState.CREATED, RunState.RUNNING)
        self._state = RunState.RUNNING

    def stop(self) -> None:
        """Move RUNNING -> STOPPED."""
        self._require(RunState.RUNNING, RunState.STOPPED)
        self._state = RunState.STOPPED

    def fail(self) -> None:
        """Move CREATED or RUNNING -> FAILED."""
        if self._state not in (RunState.CREATED, RunState.RUNNING):
            raise InvalidRunTransitionError(f"cannot fail a run in state {self._state.value}")
        self._state = RunState.FAILED

    def assign(self, draft: EventDraft) -> StrategyEvent:
        """Turn a draft into the next event: `sequence` +1, `event_id` = UUIDv5(run_id, sequence)."""
        if self._state is not RunState.RUNNING:
            raise InvalidRunTransitionError(f"a run in state {self._state.value} cannot produce events")
        self._last_sequence += 1
        return StrategyEvent(
            event_id=uuid.uuid5(self._run_id, str(self._last_sequence)),
            run_id=self._run_id,
            strategy_id=self._strategy_id,
            sequence=self._last_sequence,
            type=draft.type,
            event_time=draft.event_time,
            content=draft.content,
            details=draft.details,
        )

    def _require(self, expected: RunState, target: RunState) -> None:
        if self._state is not expected:
            raise InvalidRunTransitionError(f"cannot move from {self._state.value} to {target.value}")
