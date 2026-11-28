"""Adapters of the host: the system clock and the output files of tasks, seen through /proc."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

TAIL_BYTES = 64 * 1024
TAIL_LINES = 40


class SystemClock:
    """The real time, in UTC."""

    def now(self) -> datetime:
        """Return the current time."""
        return datetime.now(tz=UTC)


class ProcOutputProbe:
    """Finds the processes that hold an output file open by reading /proc/<pid>/fd (own processes only)."""

    def __init__(self, proc: Path) -> None:
        """Take the proc file system root (normally /proc)."""
        self._proc = proc
        self._open_files: set[str] | None = None

    def is_written(self, path: Path) -> bool:
        """Return whether a process holds the file open; the table of open files is read once per run."""
        if self._open_files is None:
            self._open_files = self._scan()
        return str(path) in self._open_files

    def last_write(self, path: Path) -> datetime | None:
        """Return the modification time, or None when the file is missing."""
        try:
            return datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
        except OSError:
            return None

    def tail(self, path: Path) -> list[str]:
        """Return the last lines of the file."""
        try:
            with path.open("rb") as stream:
                stream.seek(max(0, path.stat().st_size - TAIL_BYTES))
                data = stream.read()
        except OSError:
            return []
        return data.decode("utf-8", errors="replace").splitlines()[-TAIL_LINES:]

    def _scan(self) -> set[str]:
        found: set[str] = set()
        for process in self._proc.iterdir():
            if not process.name.isdigit():
                continue
            try:
                descriptors = list((process / "fd").iterdir())
            except OSError:
                continue
            for descriptor in descriptors:
                try:
                    found.add(os.readlink(descriptor))
                except OSError:
                    continue
        return found
