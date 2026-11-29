"""Ports of the usage tool: time and the snapshot store."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from usage_limit.model import UsageSnapshot


class Clock(Protocol):
    """Current time and waiting."""

    def now(self) -> datetime:
        """Return the current time, timezone-aware."""
        ...

    def sleep(self, seconds: float) -> None:
        """Wait for `seconds`."""
        ...


class SnapshotStore(Protocol):
    """The shared file of the usage snapshot."""

    def read(self) -> UsageSnapshot | None:
        """Return the stored snapshot, or None when nothing is stored yet."""
        ...

    def merge(self, snapshot: UsageSnapshot) -> UsageSnapshot:
        """Combine `snapshot` with the stored one, store the result and return it."""
        ...


class WaitLog(Protocol):
    """Where a long wait reports what happens during it."""

    def write(self, message: str) -> None:
        """Report `message` at once."""
        ...
