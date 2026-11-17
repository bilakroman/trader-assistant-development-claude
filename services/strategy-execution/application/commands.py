"""Commands received from `strategy-management`, as the application sees them."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import Enum


class CommandType(Enum):
    """Kinds of command, used as metric label."""

    RUN_START = "run.start"
    RUN_STOP = "run.stop"
    UNKNOWN = "unknown"


class CommandResult(Enum):
    """What happened to a command, used as metric label."""

    STARTED = "started"
    REJECTED = "rejected"
    STOPPED = "stopped"
    NOT_HELD = "not_held"
    DUPLICATE = "duplicate"
    INVALID = "invalid"
    FAILED = "failed"


@dataclass(frozen=True)
class StartRunCommand:
    """`run.start`: start a run of a strategy on one instrument and timeframe."""

    command_id: uuid.UUID
    run_id: uuid.UUID
    strategy_id: str
    instrument: str
    timeframe: str
    mode: str


@dataclass(frozen=True)
class StopRunCommand:
    """`run.stop`: stop a run."""

    command_id: uuid.UUID
    run_id: uuid.UUID
