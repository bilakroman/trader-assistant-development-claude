"""Wall-clock adapter."""

from __future__ import annotations

from datetime import UTC, datetime

from application.clock import Clock


class SystemClock(Clock):
    """The operating system clock."""

    def now(self) -> datetime:
        """Return the current UTC instant."""
        return datetime.now(UTC)
