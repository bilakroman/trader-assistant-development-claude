"""Ports of the waiting tool: time, the process table, commands, files and container usage."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from waitfor.processes import ProcessSnapshot

EXIT_COMMAND_NOT_FOUND = 127


class Clock(Protocol):
    """Monotonic time for the wait, wall time for the diagnosis, and waiting."""

    def now(self) -> float:
        """Return monotonic seconds."""
        ...

    def wall(self) -> datetime:
        """Return the current time, timezone-aware."""
        ...

    def sleep(self, seconds: float) -> None:
        """Wait for `seconds`."""
        ...


class ProcessTable(Protocol):
    """The processes of the machine (/proc) and signals to them by pid."""

    def snapshot(self) -> ProcessSnapshot:
        """Return the processes that run now."""
        ...

    def send(self, pid: int, signal_number: int) -> None:
        """Send a signal to `pid`; a process that has gone is not an error; raise WaitError otherwise."""
        ...


@dataclass(frozen=True)
class CommandResult:
    """What a command returned."""

    code: int
    stdout: str
    stderr: str

    def last_error_line(self) -> str:
        """Return the last non-empty line of the error output, or of the output when that is empty."""
        for text in (self.stderr, self.stdout):
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            if lines:
                return lines[-1]
        return "(no output)"


class CommandRunner(Protocol):
    """Runs an argument vector (no shell)."""

    def run(self, arguments: list[str], timeout_s: float) -> CommandResult:
        """Return the result; a missing program gives code 127; raise WaitError when the timeout passes."""
        ...


class FileSystem(Protocol):
    """The files a wait looks at."""

    def exists(self, path: Path) -> bool:
        """Return True when `path` exists."""
        ...

    def size(self, path: Path) -> int | None:
        """Return the size of `path` in bytes, None when it does not exist."""
        ...

    def tail(self, path: Path, count: int) -> list[str]:
        """Return the last `count` lines of `path`; an empty list when it cannot be read."""
        ...


class CgroupSource(Protocol):
    """Accumulated CPU and I/O of the control group of a process (a container)."""

    def usage(self, pid: int) -> tuple[int, int] | None:
        """Return (CPU microseconds, I/O bytes) of the group of `pid`; None when it cannot be read."""
        ...
