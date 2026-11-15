"""Polling with a timeout; the checks never use fixed sleeps as assertions."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")

DEFAULT_INTERVAL_S = 0.1


class PollTimeoutError(AssertionError):
    """A condition did not become true in time."""


class Poller:
    """Repeats a probe until it yields a value or the timeout expires."""

    def __init__(self, interval_s: float = DEFAULT_INTERVAL_S) -> None:
        """Create a poller that probes every interval_s seconds."""
        self._interval_s = interval_s

    def until(self, probe: Callable[[], T | None], timeout_s: float, description: str) -> T:
        """Return the first value that is not None; raise PollTimeoutError after timeout_s."""
        deadline = time.monotonic() + timeout_s
        while True:
            value = probe()
            if value is not None:
                return value
            if time.monotonic() >= deadline:
                raise PollTimeoutError(f"timed out after {timeout_s:.1f} s waiting for {description}")
            time.sleep(self._interval_s)

    def until_true(self, condition: Callable[[], bool], timeout_s: float, description: str) -> None:
        """Wait until a boolean condition holds."""
        self.until(lambda: True if condition() else None, timeout_s, description)
