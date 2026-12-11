"""Values of the load tool: samples, settings and the error type."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

CSV_HEADER = ("time", "load1", "mem_available_kib", "mem_total_kib", "swap_used_kib")
# The default names no iteration: the lead's plan sets the iteration's tag through LOAD_TAG.
DEFAULT_TAG = "dev"
TAG_PATTERN = re.compile(r"[A-Za-z0-9_.-]+")
PERCENT_BASE = 100
MIN_COLLECTOR_INTERVAL_S = 10.0
MAX_COLLECTOR_INTERVAL_S = 15.0
ROOTS_SEPARATOR = ":"
WORKTREES_SUFFIX = "-worktrees"


class LoadMonitorError(Exception):
    """A failure the user can fix: bad setting, missing or unreadable file, unreadable host data."""


@dataclass(frozen=True)
class LoadSample:
    """One row of the CSV file."""

    time: datetime
    load1: float
    mem_available_kib: int
    mem_total_kib: int
    swap_used_kib: int

    def to_row(self) -> list[str]:
        """Return the CSV fields of this sample."""
        stamp = self.time.astimezone(UTC).isoformat(timespec="seconds")
        return [stamp, f"{self.load1:g}", str(self.mem_available_kib), str(self.mem_total_kib),
                str(self.swap_used_kib)]  # fmt: skip

    @classmethod
    def from_row(cls, row: list[str]) -> LoadSample:
        """Parse the CSV fields of one row; raise LoadMonitorError when they are not a sample."""
        try:
            time = datetime.fromisoformat(row[0])
            if time.tzinfo is None:
                raise ValueError("time has no timezone")
            return cls(time, float(row[1]), int(row[2]), int(row[3]), int(row[4]))
        except (ValueError, IndexError) as error:
            raise LoadMonitorError(f"bad row {row!r}: {error}") from error

    def memory_available_percent(self) -> float:
        """Return the available memory as a share of the total, in percent."""
        return PERCENT_BASE * self.mem_available_kib / self.mem_total_kib


@dataclass(frozen=True)
class Settings:
    """Every threshold, duration and path of the tool; each has an environment variable."""

    directory: Path
    tag: str
    sample_s: float
    poll_s: float
    warn: float
    warn_s: float
    high: float
    high_s: float
    mem_s: float
    mem_full_percent: float
    wait_max_s: float
    agent_roots: tuple[Path, ...]
    compose_project: str

    def stale_after_s(self) -> float:
        """Return the age of the newest row after which the collector counts as stopped."""
        return 4 * self.sample_s

    def collector_interval_s(self) -> float:
        """Return the sampling interval of the collector; it must be 10 to 15 seconds."""
        if not MIN_COLLECTOR_INTERVAL_S <= self.sample_s <= MAX_COLLECTOR_INTERVAL_S:
            raise LoadMonitorError(
                f"LOAD_SAMPLE_S={self.sample_s:g} is outside {MIN_COLLECTOR_INTERVAL_S:g}"
                f"-{MAX_COLLECTOR_INTERVAL_S:g} seconds"
            )
        return self.sample_s


class SettingsReader:
    """Builds Settings from an environment mapping."""

    def __init__(self, environment: Mapping[str, str], home: Path, repository: Path) -> None:
        """Read `environment`; `home` and `repository` give the defaults of paths."""
        self._environment = environment
        self._home = home
        self._repository = repository

    def read(self) -> Settings:
        """Return validated settings; raise LoadMonitorError for a bad value."""
        tag = self._environment.get("LOAD_TAG", DEFAULT_TAG)
        if not TAG_PATTERN.fullmatch(tag):
            raise LoadMonitorError(f"LOAD_TAG={tag!r} may hold only letters, digits, '_', '.' and '-'")
        directory = self._environment.get("LOAD_MONITOR_DIR")
        return Settings(
            directory=Path(directory) if directory else self._home / ".claude" / "dev-monitoring",
            tag=tag,
            sample_s=self._number("LOAD_SAMPLE_S", 15),
            poll_s=self._number("LOAD_POLL_S", 15),
            warn=self._number("LOAD_WARN", 5),
            warn_s=self._number("LOAD_WARN_S", 600),
            high=self._number("LOAD_HIGH", 7),
            high_s=self._number("LOAD_HIGH_S", 300),
            mem_s=self._number("LOAD_MEM_S", 300),
            mem_full_percent=self._number("LOAD_MEM_FULL_PERCENT", 2),
            wait_max_s=self._number("LOAD_WAIT_MAX_S", 6 * 3600),
            agent_roots=self._roots(),
            compose_project=self._environment.get("COMPOSE_PROJECT_NAME") or "trader-assistant",
        )

    def _number(self, name: str, default: float) -> float:
        raw = self._environment.get(name)
        if raw is None or raw == "":
            return default
        try:
            value = float(raw)
        except ValueError as error:
            raise LoadMonitorError(f"{name}={raw!r} is not a number") from error
        if value <= 0:
            raise LoadMonitorError(f"{name}={raw!r} must be positive")
        return value

    def _roots(self) -> tuple[Path, ...]:
        configured = self._environment.get("LOAD_AGENT_ROOTS")
        if configured:
            return tuple(Path(part) for part in configured.split(ROOTS_SEPARATOR) if part)
        worktrees = self._repository.parent / (self._repository.name + WORKTREES_SUFFIX)
        roots = [self._repository]
        if worktrees.is_dir():
            roots.append(worktrees)
        return tuple(roots)
