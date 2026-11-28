"""Value objects: agents, their background tasks, plan progress and the findings about them."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path


class AgentStatusError(Exception):
    """Raised when the input of the tool cannot be used (missing directory, bad option)."""


class TaskKind(Enum):
    """What started a background task."""

    COMMAND = "command"
    MONITOR = "monitor"


class TaskOutcome(Enum):
    """How a background task ended, as its end notice says."""

    COMPLETED = "completed"
    FAILED = "failed"
    STOPPED = "stopped"


class TurnState(Enum):
    """Where the agent is in its turn, judged by the last entry of its transcript."""

    TOOL_RUNNING = "tool running"
    MODEL_TURN = "model turn"
    TURN_ENDED = "turn ended"


class AgentKind(Enum):
    """The main session (the lead) or a subagent started by it."""

    LEAD = "lead"
    SUBAGENT = "subagent"


@dataclass(frozen=True)
class TaskEnd:
    """The end notice of a background task."""

    at: datetime
    outcome: TaskOutcome
    summary: str


@dataclass(frozen=True)
class BackgroundTask:
    """A command or a monitor that an agent started in the background."""

    task_id: str
    kind: TaskKind
    description: str
    output_file: Path | None
    started_at: datetime
    end: TaskEnd | None
    expires_at: datetime | None

    def ended(self, end: TaskEnd) -> BackgroundTask:
        """Return the same task with its end notice."""
        return BackgroundTask(
            self.task_id, self.kind, self.description, self.output_file, self.started_at, end, self.expires_at
        )

    @property
    def is_running(self) -> bool:
        """Return whether no end notice has arrived yet."""
        return self.end is None

    def is_running_at(self, now: datetime) -> bool:
        """Return whether the task still runs: no end notice and, for a monitor, not expired."""
        return self.is_running and (self.expires_at is None or now < self.expires_at)


@dataclass(frozen=True)
class AgentSnapshot:
    """What one transcript says about its agent."""

    agent_id: str
    label: str
    kind: AgentKind
    last_event_at: datetime
    last_action: str
    turn_state: TurnState
    tasks: tuple[BackgroundTask, ...]
    failure: str | None

    def running_tasks(self, now: datetime) -> tuple[BackgroundTask, ...]:
        """Return the tasks that still run at the given time."""
        return tuple(task for task in self.tasks if task.is_running_at(now))


@dataclass(frozen=True)
class PlanProgress:
    """Progress of one plan file: ticked steps and the first open step."""

    name: str
    done: int
    total: int
    current_step: str
    updated_at: datetime


class Severity(Enum):
    """How urgent a finding is."""

    ALERT = "ALERT"
    WARNING = "WARN"


@dataclass(frozen=True)
class Finding:
    """One thing the owner should look at."""

    severity: Severity
    code: str
    agent_label: str
    message: str


class AgentState(Enum):
    """The state shown for an agent; FINISHED and FAILED agents are done."""

    WORKING = "working"
    THINKING = "thinking"
    WAITING = "waiting"
    IDLE = "idle"
    FINISHED = "finished"
    FAILED = "failed"

    @property
    def is_done(self) -> bool:
        """Return whether the agent will not act again by itself."""
        return self in (AgentState.FINISHED, AgentState.FAILED)


@dataclass(frozen=True)
class TaskView:
    """A background task as shown: its owner, whether a process still writes it, how long it is quiet."""

    owner: str
    task: BackgroundTask
    running: bool
    process_alive: bool
    quiet_seconds: float | None


@dataclass(frozen=True)
class AgentView:
    """An agent as shown: state, age of its last event, last action."""

    label: str
    state: AgentState
    age_seconds: float
    last_action: str


@dataclass(frozen=True)
class StatusReport:
    """Everything the renderer prints."""

    generated_at: datetime
    agents: tuple[AgentView, ...]
    tasks: tuple[TaskView, ...]
    plans: tuple[PlanProgress, ...]
    findings: tuple[Finding, ...]

    @property
    def has_alerts(self) -> bool:
        """Return whether any finding is an alert."""
        return any(finding.severity is Severity.ALERT for finding in self.findings)
