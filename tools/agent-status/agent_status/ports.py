"""Ports of the status analysis: time, the output files of tasks, the agents and the plans."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Protocol

from agent_status.model import AgentSnapshot, PlanProgress


class Clock(Protocol):
    """Current time."""

    def now(self) -> datetime:
        """Return the current time, timezone-aware."""
        ...


class OutputProbe(Protocol):
    """Looks at the output file of a background task without changing it."""

    def is_written(self, path: Path) -> bool:
        """Return whether a running process holds the file open."""
        ...

    def last_write(self, path: Path) -> datetime | None:
        """Return the time of the last write, or None when the file does not exist."""
        ...

    def tail(self, path: Path) -> list[str]:
        """Return the last lines of the file (empty when it does not exist)."""
        ...


class AgentSource(Protocol):
    """The agents whose transcripts changed within the window."""

    def agents(self) -> list[AgentSnapshot]:
        """Return the lead sessions and their subagents."""
        ...


class PlanSource(Protocol):
    """The plan files changed within the window."""

    def plans(self) -> list[PlanProgress]:
        """Return the progress of each plan."""
        ...
