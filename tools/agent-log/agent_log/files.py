"""The log file: appended under an exclusive lock."""

import fcntl
import os
from pathlib import Path

from agent_log.model import Entry
from agent_log.ports import Clock

FILE_MODE = 0o644


class LogFile:
    """A file of one-line entries that several processes append to."""

    def __init__(self, path: Path) -> None:
        """Append to ``path``."""
        self._path = path

    def append(self, entry: Entry, clock: Clock) -> None:
        """Write one entry; the time is taken under the lock, so the file stays in the order of time."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(self._path, os.O_RDWR | os.O_APPEND | os.O_CREAT, FILE_MODE)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            data = entry.line(clock.now()).encode("utf-8")
            if self._ends_inside_a_line(descriptor):
                data = b"\n" + data
            while data:
                data = data[os.write(descriptor, data) :]
        finally:
            os.close(descriptor)

    def _ends_inside_a_line(self, descriptor: int) -> bool:
        """Tell whether a hand edit left the last line without its end."""
        size = os.fstat(descriptor).st_size
        return size > 0 and os.pread(descriptor, 1, size - 1) != b"\n"
