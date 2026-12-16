"""The clock of the host."""

from datetime import UTC, datetime


class SystemClock:
    """UTC time of the host."""

    def now(self) -> datetime:
        """Return the present moment."""
        return datetime.now(UTC)
