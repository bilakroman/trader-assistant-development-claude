"""Sources of changed paths: a list on stdin or a file, and the git working copy."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, Protocol, TextIO

from plan_elements.errors import ChangedPathsError


class CompletedCommand(Protocol):
    """The part of subprocess.CompletedProcess the runner reads."""

    returncode: int
    stdout: str
    stderr: str


class CommandRunner(Protocol):
    """Runs a command and returns its standard output lines."""

    def run(self, command: Sequence[str]) -> list[str]:
        """Run the command; a failure is a ChangedPathsError."""
        ...

    def succeeds(self, command: Sequence[str]) -> bool:
        """Run the command for its exit code only: whether it exited 0."""
        ...


class SubprocessRunner:
    """CommandRunner over subprocess.run (the function is injected)."""

    def __init__(self, run: Callable[..., Any]) -> None:
        """Take the subprocess.run function."""
        self._run = run

    def run(self, command: Sequence[str]) -> list[str]:
        """Run the command and return the non-empty output lines."""
        result = self._execute(command)
        if result.returncode != 0:
            raise ChangedPathsError(f"{' '.join(command)} failed: {result.stderr.strip()}")
        return [line for line in result.stdout.splitlines() if line]

    def succeeds(self, command: Sequence[str]) -> bool:
        """Run the command and return whether it exited 0; one that cannot start is a ChangedPathsError."""
        return self._execute(command).returncode == 0

    def _execute(self, command: Sequence[str]) -> CompletedCommand:
        try:
            result: CompletedCommand = self._run(list(command), capture_output=True, text=True, check=False)
        except OSError as error:
            raise ChangedPathsError(f"cannot run {command[0]}: {error}") from error
        return result


class StreamPaths:
    """Changed paths, one per line, from a text stream."""

    def __init__(self, stream: TextIO) -> None:
        """Take the stream."""
        self._stream = stream

    def collect(self) -> list[str]:
        """Return the paths without blank lines or repeats, in order."""
        lines = (line.strip() for line in self._stream.read().splitlines())
        return list(dict.fromkeys(line for line in lines if line))


class GitPaths:
    """Changed paths of a working copy against a base: committed, uncommitted and untracked."""

    def __init__(self, runner: CommandRunner, base: str) -> None:
        """Take the command runner and the base reference."""
        self._runner = runner
        self._base = base

    def collect(self) -> list[str]:
        """Return the paths without repeats, in order."""
        found = [
            *self._runner.run(["git", "diff", "--name-only", f"{self._base}...HEAD"]),
            *self._runner.run(["git", "diff", "--name-only", "HEAD"]),
            *self._runner.run(["git", "ls-files", "--others", "--exclude-standard"]),
        ]
        return list(dict.fromkeys(found))
