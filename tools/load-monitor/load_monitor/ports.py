"""Ports of the load tool: time, the host and the lists of processes and containers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol


class Clock(Protocol):
    """Current time and waiting."""

    def now(self) -> datetime:
        """Return the current time, timezone-aware."""
        ...

    def sleep(self, seconds: float) -> None:
        """Wait for `seconds`."""
        ...


class StopSignal(Protocol):
    """A request to stop that also serves as the collector's wait between samples."""

    def wait(self, seconds: float) -> bool:
        """Wait up to `seconds`; return True when a stop was requested."""
        ...


class ProcFiles(Protocol):
    """The two kernel files the collector reads."""

    def loadavg(self) -> str:
        """Return the text of /proc/loadavg."""
        ...

    def meminfo(self) -> str:
        """Return the text of /proc/meminfo."""
        ...


@dataclass(frozen=True)
class ProcessInfo:
    """A running process as the agents' attribution needs it."""

    pid: int
    cpu_percent: float
    command: str
    working_directory: Path | None


@dataclass(frozen=True)
class ContainerInfo:
    """A running container as the agents' attribution needs it."""

    name: str
    cpu_percent: float
    compose_project: str
    working_directory: Path | None


class ProcessSource(Protocol):
    """Lists the running processes."""

    def processes(self) -> list[ProcessInfo]:
        """Return the processes; raise LoadMonitorError when they cannot be read."""
        ...


class ContainerSource(Protocol):
    """Lists the running containers."""

    def containers(self) -> list[ContainerInfo]:
        """Return the containers; raise LoadMonitorError when they cannot be read."""
        ...


class Spawner(Protocol):
    """Starts the collector as a detached process of the user session."""

    def spawn(self, log_path: Path) -> int:
        """Start the collector, appending its messages to `log_path`; return its pid."""
        ...


class ProcessTable(Protocol):
    """Questions about a process id."""

    def is_collector(self, pid: int) -> bool:
        """Return True when `pid` is a running collector of this tool."""
        ...

    def terminate(self, pid: int) -> None:
        """Ask the process `pid` to stop."""
        ...


class CommandRunner(Protocol):
    """Runs an external command and returns what it printed."""

    def run(self, arguments: list[str]) -> str:
        """Return the standard output; raise LoadMonitorError when the command fails or is missing."""
        ...
