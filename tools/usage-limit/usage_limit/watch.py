"""The lead's checks: the current level, the wait for the pause and the wait for the resume."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from enum import Enum

from usage_limit.model import StaleUsageError, UsageLimitError, UsageSnapshot
from usage_limit.policy import UsageLevel, UsagePolicy
from usage_limit.ports import Clock, SnapshotStore, WaitLog

# The resume wait sleeps in short steps and looks at the real time after each, so a suspended laptop or a
# changed clock does not delay it.
RESUME_STEP = timedelta(seconds=30)


@dataclass(frozen=True)
class UsageReading:
    """The five-hour usage at one moment and the level it gives."""

    used_percentage: float
    resets_at: datetime
    seven_day_percentage: float | None
    level: UsageLevel

    def describe(self, zone: tzinfo | None) -> str:
        """Return one line for the lead."""
        seven_day = "n/a" if self.seven_day_percentage is None else f"{self.seven_day_percentage:.0f}%"
        resets = self.resets_at.astimezone(zone).strftime("%Y-%m-%d %H:%M %Z")
        return f"5h {self.used_percentage:.0f}% (resets {resets}), 7d {seven_day}: {self.level.value}"


class UsageReader:
    """Reads the fresh snapshot and applies the policy."""

    def __init__(self, store: SnapshotStore, policy: UsagePolicy, clock: Clock, max_age: timedelta) -> None:
        """Collaborators: the store, the policy, the clock; snapshots older than `max_age` are refused."""
        self._store = store
        self._policy = policy
        self._clock = clock
        self._max_age = max_age

    def current(self) -> UsageReading:
        """Return the current reading, or fail when the data is missing or stale."""
        now = self._clock.now()
        snapshot = self._store.read()
        if snapshot is None:
            raise UsageLimitError(
                "no usage data yet: install the status line (make usage-statusline-install)"
            )
        snapshot.ensure_fresh(now, self._max_age)
        window = snapshot.five_hour_window()
        used = window.used_at(now)
        return UsageReading(used, window.resets_at, self._seven_day(snapshot, now), self._policy.level(used))

    @staticmethod
    def _seven_day(snapshot: UsageSnapshot, now: datetime) -> float | None:
        return snapshot.seven_day.used_at(now) if snapshot.seven_day else None


class StopWaitResult(Enum):
    """How the wait for the pause ended."""

    PAUSE = "pause"
    TIMEOUT = "timeout"


class StopWatcher:
    """Waits until the five-hour usage reaches the pause threshold.

    Stale data does not end the wait: the status line stops while a dialog hides it, and a session woken for
    that would only start the wait again. The watcher reports the gap and keeps checking.
    """

    def __init__(
        self, reader: UsageReader, clock: Clock, interval: timedelta, timeout: timedelta, log: WaitLog
    ) -> None:
        """Check every `interval`; give up after `timeout`; report gaps of fresh data to `log`."""
        self._reader = reader
        self._clock = clock
        self._interval = interval
        self._timeout = timeout
        self._log = log

    def wait(self) -> tuple[StopWaitResult, UsageReading | None]:
        """Return PAUSE with the reading at the threshold, or TIMEOUT with the last fresh reading."""
        deadline = self._clock.now() + self._timeout
        last: UsageReading | None = None
        stale = False
        while True:
            try:
                reading = self._reader.current()
            except StaleUsageError as error:
                if not stale:
                    self._log.write(f"warning: {error}; waiting on")
                stale = True
            else:
                if stale:
                    self._log.write("usage data is fresh again")
                stale = False
                last = reading
                if reading.level is UsageLevel.PAUSE:
                    return StopWaitResult.PAUSE, reading
            if self._clock.now() >= deadline:
                return StopWaitResult.TIMEOUT, last
            self._clock.sleep(self._interval.total_seconds())


class ResumeWatcher:
    """Waits until the stored five-hour window has reset, plus a margin."""

    def __init__(self, store: SnapshotStore, clock: Clock, margin: timedelta, max_wait: timedelta) -> None:
        """Wait `margin` past the reset; refuse a wait longer than `max_wait`."""
        self._store = store
        self._clock = clock
        self._margin = margin
        self._max_wait = max_wait

    def resume_time(self) -> datetime:
        """Return the moment work may resume: the reset of the stored window plus the margin."""
        snapshot = self._store.read()
        if snapshot is None:
            raise UsageLimitError("no usage data: the reset time is unknown")
        return snapshot.five_hour_window().resets_at + self._margin

    def wait(self, until: datetime) -> None:
        """Wait until `until`; fail at once when it lies further ahead than the maximum wait."""
        if until - self._clock.now() > self._max_wait:
            raise UsageLimitError(f"resume time {until.isoformat()} is further ahead than {self._max_wait}")
        while (remaining := until - self._clock.now()) > timedelta(0):
            self._clock.sleep(min(remaining, RESUME_STEP).total_seconds())
