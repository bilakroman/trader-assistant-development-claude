"""The wait loop: observe the owner of the event until it happens, stalls or the safety time passes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from waitfor.model import PREFIX, Event, Outcome, Result, WaitError
from waitfor.ports import Clock, FileSystem
from waitfor.processes import Signature
from waitfor.progress import ProgressTracker, StuckRule

LOG_LINES = 10


@dataclass(frozen=True)
class Observation:
    """What one look at the owner of the event found: the progress signature, and the event if any."""

    signature: Signature
    event: Event | None = None


class Watch(Protocol):
    """The owner of the event a wait is for."""

    def subject(self) -> str:
        """Return what is waited for, for the start and result lines."""
        ...

    def observe(self) -> Observation:
        """Look once; raise WaitError when the source cannot be read or the object does not exist."""
        ...

    def diagnosis(self) -> list[str]:
        """Return the state found by the last look, for a wait that ends stuck or by timeout."""
        ...


class LogFollower:
    """The `--log` file of a wait: its growth is progress, its last lines go into the diagnosis."""

    def __init__(self, path: Path, files: FileSystem) -> None:
        """Follow `path`."""
        self._path = path
        self._files = files

    def signature(self) -> Signature:
        """Return the size of the file."""
        return (self._files.size(self._path),)

    def diagnosis(self) -> list[str]:
        """Return the last lines of the file."""
        lines = self._files.tail(self._path, LOG_LINES)
        if not lines:
            return [f"log {self._path}: no lines"]
        return [f"last lines of {self._path}:"] + [f"  | {line}" for line in lines]


@dataclass(frozen=True)
class WaitPolicy:
    """Polling interval, the stuck rule and the safety time."""

    poll_s: float
    rule: StuckRule
    max_s: float

    def describe(self) -> str:
        """Return the policy in words, for the start line."""
        return f"poll {self.poll_s:g} s, stuck after {self.rule.describe()}, safety {self.max_s:g} s"


class Waiter:
    """Runs one wait and returns its one result."""

    def __init__(self, watch: Watch, policy: WaitPolicy, clock: Clock, log: LogFollower | None) -> None:
        """Wait for `watch` under `policy`; `log` adds its growth to the progress."""
        self._watch = watch
        self._policy = policy
        self._clock = clock
        self._log = log

    def start_line(self) -> str:
        """Return the one line printed when the wait starts."""
        return f"{PREFIX}waiting for {self._watch.subject()} ({self._policy.describe()})"

    def wait(self) -> Result:
        """Wait until the event, no progress, the safety time or an error."""
        started = self._clock.now()
        try:
            return self._loop(started)
        except WaitError as error:
            return Result(Outcome.ERROR, self._watch.subject(), str(error), self._clock.now() - started)

    def _loop(self, started: float) -> Result:
        observation = self._watch.observe()
        tracker = ProgressTracker(self._policy.rule, started, self._signature(observation))
        while observation.event is None:
            now = self._clock.now()
            if tracker.is_stuck(now):
                return self._unfinished(Outcome.STUCK, "no progress", tracker, started)
            if now - started >= self._policy.max_s:
                return self._unfinished(
                    Outcome.TIMEOUT, "the safety time WAIT_MAX_S passed", tracker, started
                )
            self._clock.sleep(min(self._policy.poll_s, self._policy.max_s - (now - started)))
            observation = self._watch.observe()
            tracker.observe(self._clock.now(), self._signature(observation))
        event = observation.event
        return Result(
            event.outcome, self._watch.subject(), event.detail, self._clock.now() - started, event.diagnosis
        )

    def _signature(self, observation: Observation) -> Signature:
        log = self._log.signature() if self._log is not None else ()
        return observation.signature + log

    def _unfinished(self, outcome: Outcome, detail: str, tracker: ProgressTracker, started: float) -> Result:
        now = self._clock.now()
        diagnosis = [tracker.describe(now, self._clock.wall()), *self._watch.diagnosis()]
        if self._log is not None:
            diagnosis.extend(self._log.diagnosis())
        return Result(outcome, self._watch.subject(), detail, now - started, tuple(diagnosis))
