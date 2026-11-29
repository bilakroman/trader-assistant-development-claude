"""Value objects of the account usage limits: one limit window and a snapshot of both windows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

# Two reports of the same window may round its reset time differently.
SAME_WINDOW_TOLERANCE = timedelta(seconds=60)
FULL_PERCENTAGE = 100.0


class UsageLimitError(Exception):
    """The usage data is missing, stale or invalid, or a wait cannot be done."""


class StaleUsageError(UsageLimitError):
    """The stored usage data is older than allowed: no status line has written it lately."""


@dataclass(frozen=True)
class LimitWindow:
    """The used share of one rate-limit window and the time the window resets."""

    used_percentage: float
    resets_at: datetime

    def __post_init__(self) -> None:
        """Reject a negative share and a reset time without a time zone."""
        if self.used_percentage < 0:
            raise UsageLimitError(f"used percentage must not be negative: {self.used_percentage}")
        if self.resets_at.tzinfo is None:
            raise UsageLimitError("reset time must carry a time zone")

    def used_at(self, now: datetime) -> float:
        """Return the used share at `now`: after the reset the window starts empty."""
        if now >= self.resets_at:
            return 0.0
        return self.used_percentage

    def merged_with(self, other: LimitWindow | None) -> LimitWindow:
        """Return the more recent knowledge of the window.

        Several Claude Code sessions write the same file; an idle one still holds an older value. Within one
        window the used share only grows, so the larger share wins; a later window replaces an earlier one.
        """
        if other is None:
            return self
        if abs(self.resets_at - other.resets_at) <= SAME_WINDOW_TOLERANCE:
            return LimitWindow(
                max(self.used_percentage, other.used_percentage), max(self.resets_at, other.resets_at)
            )
        return self if self.resets_at > other.resets_at else other


@dataclass(frozen=True)
class UsageSnapshot:
    """What is known about the five-hour and the seven-day window, and when it was written."""

    five_hour: LimitWindow | None
    seven_day: LimitWindow | None
    written_at: datetime

    def merged_with(self, stored: UsageSnapshot | None) -> UsageSnapshot:
        """Return this snapshot combined with the one already stored."""
        if stored is None:
            return self
        return UsageSnapshot(
            self._merge(self.five_hour, stored.five_hour),
            self._merge(self.seven_day, stored.seven_day),
            max(self.written_at, stored.written_at),
        )

    def five_hour_window(self) -> LimitWindow:
        """Return the five-hour window, or fail when it is unknown."""
        if self.five_hour is None:
            raise UsageLimitError("the five-hour window is not known yet")
        return self.five_hour

    def ensure_fresh(self, now: datetime, max_age: timedelta) -> None:
        """Fail when the snapshot is older than `max_age`: the status line no longer runs."""
        age = now - self.written_at
        if age > max_age:
            raise StaleUsageError(
                f"usage data is {int(age.total_seconds())} s old (limit {int(max_age.total_seconds())} s): "
                "is a Claude Code session with the usage status line running?"
            )

    @staticmethod
    def _merge(new: LimitWindow | None, stored: LimitWindow | None) -> LimitWindow | None:
        if new is None:
            return stored
        return new.merged_with(stored)
