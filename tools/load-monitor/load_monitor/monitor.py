"""The monitor: reads the newest CSV file and ends once, with the first critical signal (D-082)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TextIO

from load_monitor.attribution import HeavyReport
from load_monitor.model import LoadSample, Settings
from load_monitor.ports import Clock
from load_monitor.storage import CsvReader, LoadFiles

EXIT_CRITICAL = 0
EXIT_TIMEOUT = 3
EXIT_COLLECTOR_STOPPED = 4
PREFIX = "load-monitor: "
START_COMMAND = "make load-collector-start"


@dataclass(frozen=True)
class Evidence:
    """A rule that holds: how long, and how bad."""

    rule: str
    duration_s: float
    limit_s: float
    worst: str


class Rule(ABC):
    """One critical condition: a sample is breached, and a run of breached samples lasts too long."""

    def __init__(self, description: str, limit_s: float) -> None:
        """Name the rule by `description`; the run must last more than `limit_s` seconds."""
        self._description = description
        self._limit_s = limit_s

    @abstractmethod
    def breached(self, sample: LoadSample) -> bool:
        """Return True when this sample breaks the rule."""

    @abstractmethod
    def worst(self, run: list[LoadSample]) -> str:
        """Return the worst value of a run, with its unit."""

    def evidence(self, samples: list[LoadSample]) -> Evidence | None:
        """Return the evidence when the run of breached samples that ends at the newest one is too long."""
        run: list[LoadSample] = []
        for sample in reversed(samples):
            if not self.breached(sample):
                break
            run.append(sample)
        if not run:
            return None
        duration = (run[0].time - run[-1].time).total_seconds()
        if duration <= self._limit_s:
            return None
        return Evidence(self._description, duration, self._limit_s, self.worst(run))


class LoadRule(Rule):
    """Load above a threshold."""

    def __init__(self, threshold: float, limit_s: float) -> None:
        """Critical when load1 stays above `threshold` for more than `limit_s` seconds."""
        super().__init__(f"load above {threshold:g} for more than {limit_s:g} s in a row", limit_s)
        self._threshold = threshold

    def breached(self, sample: LoadSample) -> bool:
        """Return True when load1 is above the threshold."""
        return sample.load1 > self._threshold

    def worst(self, run: list[LoadSample]) -> str:
        """Return the highest load1 of the run."""
        return f"maximum load {max(item.load1 for item in run):g}"


class MemoryRule(Rule):
    """Memory fully used: available memory at or below a share of the total."""

    def __init__(self, full_percent: float, limit_s: float) -> None:
        """Be critical when available memory stays at or below `full_percent` % for over `limit_s` s."""
        super().__init__(
            f"memory fully used (available at most {full_percent:g} % of total) "
            f"for more than {limit_s:g} s in a row",
            limit_s,
        )
        self._full_percent = full_percent

    def breached(self, sample: LoadSample) -> bool:
        """Return True when the available share is at or below the full-use share."""
        return sample.memory_available_percent() <= self._full_percent

    def worst(self, run: list[LoadSample]) -> str:
        """Return the lowest available share of the run."""
        return f"minimum available {min(item.memory_available_percent() for item in run):.2f} %"


@dataclass(frozen=True)
class MonitorResult:
    """How a wait ended."""

    code: int
    message: list[str]


class Monitor:
    """Polls the newest CSV file until a rule holds, the collector stops or the wait time is over."""

    def __init__(
        self, settings: Settings, files: LoadFiles, clock: Clock, heavy: HeavyReport, out: TextIO
    ) -> None:
        """Collaborators: settings, the log directory, the clock, the attribution and the output stream."""
        self._settings = settings
        self._files = files
        self._clock = clock
        self._heavy = heavy
        self._out = out
        self._rules: list[Rule] = [
            LoadRule(settings.warn, settings.warn_s),
            LoadRule(settings.high, settings.high_s),
            MemoryRule(settings.mem_full_percent, settings.mem_s),
        ]

    def wait(self) -> MonitorResult:
        """Print one start line, then nothing until the result; return the result."""
        started = self._clock.now()
        newest = self._files.newest()
        self._out.write(
            f"{PREFIX}watching {newest.name} every {self._settings.poll_s:g} s "
            f"for at most {self._settings.wait_max_s:g} s\n"
        )
        self._out.flush()
        while True:
            result = self._check(started)
            if result is not None:
                return result
            self._clock.sleep(self._settings.poll_s)

    def _check(self, started: datetime) -> MonitorResult | None:
        samples = CsvReader(self._files.newest()).samples()
        now = self._clock.now()
        stopped = self._stopped(samples, now - started)
        if stopped is not None:
            return stopped
        for rule in self._rules:
            evidence = rule.evidence(samples)
            if evidence is not None:
                return self._critical(evidence)
        if now - started >= timedelta(seconds=self._settings.wait_max_s):
            return MonitorResult(
                EXIT_TIMEOUT,
                [
                    f"{PREFIX}TIMEOUT: no critical signal in {self._settings.wait_max_s:g} s; "
                    "start the monitor again"
                ],
            )
        return None

    def _stopped(self, samples: list[LoadSample], waited: timedelta) -> MonitorResult | None:
        limit = timedelta(seconds=self._settings.stale_after_s())
        age = self._clock.now() - samples[-1].time if samples else waited
        if age <= limit:
            return None
        return MonitorResult(
            EXIT_COLLECTOR_STOPPED,
            [
                f"{PREFIX}COLLECTOR STOPPED: the newest row is {age.total_seconds():.0f} s old "
                f"(limit {limit.total_seconds():g} s, four sampling intervals); "
                f"start it with: {START_COMMAND}"
            ],
        )

    def _critical(self, evidence: Evidence) -> MonitorResult:
        lines = [
            f"{PREFIX}CRITICAL: {evidence.rule}; observed {evidence.duration_s:.0f} s "
            f"(maximum allowed {evidence.limit_s:g} s), {evidence.worst}",
            f"{PREFIX}pause what gives the greatest effect (AGENTS.md, host load). Heaviest agent load:",
        ]
        return MonitorResult(EXIT_CRITICAL, lines + self._heavy.lines())
