"""Status of a run as the executor reports it to `strategy-management`."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import Enum


class ReportedState(Enum):
    """States the executor reports (`run-status.schema.json`)."""

    RUNNING = "running"
    STOPPED = "stopped"
    FAILED = "failed"


class StatusReason(Enum):
    """Why a run stopped or failed (`run-status.schema.json`)."""

    USER_REQUEST = "user_request"
    SHUTDOWN = "shutdown"
    PROCESS_EXITED = "process_exited"
    DATA_REWOUND = "data_rewound"
    START_REJECTED = "start_rejected"


@dataclass(frozen=True)
class RunStatusReport:
    """One `run.status` message: immutable."""

    run_id: uuid.UUID
    state: ReportedState
    reason: StatusReason | None = None
    command_id: uuid.UUID | None = None
    detail: str | None = None
