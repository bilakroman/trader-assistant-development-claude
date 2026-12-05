"""Detection of a wait without progress: the signature has not changed for too long."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from waitfor.processes import Signature


@dataclass(frozen=True)
class StuckRule:
    """Stuck after max(minimum, factor x the longest gap between changes seen in this wait)."""

    minimum_s: float
    factor: float

    def limit_s(self, longest_gap_s: float) -> float:
        """Return the time without change after which the wait is stuck."""
        return max(self.minimum_s, self.factor * longest_gap_s)

    def describe(self) -> str:
        """Return the rule in words."""
        return f"max({self.minimum_s:g} s, {self.factor:g} x longest gap)"


class ProgressTracker:
    """Keeps the progress signature of a wait, its last change and the longest gap between changes."""

    def __init__(self, rule: StuckRule, started_at: float, signature: Signature) -> None:
        """Start with the first signature, seen at `started_at`."""
        self._rule = rule
        self._signature = signature
        self._last_change = started_at
        self._longest_gap = 0.0
        self._changes = 0

    def observe(self, at: float, signature: Signature) -> None:
        """Record the signature seen at `at`."""
        if signature == self._signature:
            return
        self._longest_gap = max(self._longest_gap, at - self._last_change)
        self._last_change = at
        self._signature = signature
        self._changes += 1

    def is_stuck(self, at: float) -> bool:
        """Return True when the signature has not changed for the limit of the rule."""
        return at - self._last_change >= self._rule.limit_s(self._longest_gap)

    def describe(self, at: float, wall_at: datetime) -> str:
        """Return the state of the progress: changes, the time of the last change and the limit."""
        limit = self._rule.limit_s(self._longest_gap)
        silent = at - self._last_change
        last = (wall_at - timedelta(seconds=silent)).isoformat(timespec="seconds")
        return (
            f"progress: {self._changes} changes, last change at {last} ({silent:.0f} s ago), "
            f"longest gap {self._longest_gap:.0f} s, stuck limit {limit:.0f} s ({self._rule.describe()})"
        )
