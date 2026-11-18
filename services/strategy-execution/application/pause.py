"""Port: waiting for a short time."""

from __future__ import annotations

from abc import ABC, abstractmethod


class Pause(ABC):
    """Lets the calling thread wait; injected so tests need no real time."""

    @abstractmethod
    def wait(self, seconds: float) -> None:
        """Return after about `seconds` seconds."""
