"""What the writing of an entry needs from outside."""

from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    """The source of the time of an entry."""

    def now(self) -> datetime:
        """Return the present moment in UTC."""
        ...
