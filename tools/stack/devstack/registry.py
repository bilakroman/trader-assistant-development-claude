"""The registry of the users of the dev stack: which agent holds which service container (D-092 item 4)."""

import fcntl
import json
import os
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

REGISTRY_FILE = "registry.json"
LOCK_FILE = "registry.lock"
SHARED_SERVICES = frozenset(
    {
        "postgres",
        "redis",
        "rabbitmq",
        "rabbitmq-init",
        "kafka",
        "kafka-init",
        "kafka-ui",
        "prometheus",
        "loki",
        "alloy",
        "grafana",
        "acceptance",
    }
)


class RegistryError(ValueError):
    """The registry cannot be read or the request is invalid."""


class ServiceBusyError(RegistryError):
    """A service is held by another agent that still runs."""

    def __init__(self, busy: "dict[str, RegistryEntry]") -> None:
        """Name every busy service with its holder."""
        self.busy = busy
        details = ", ".join(
            f"{service} (agent '{entry.agent}', pid {entry.pid}, since {entry.since})"
            for service, entry in sorted(busy.items())
        )
        super().__init__(f"busy: held by another agent: {details}; nothing was started or restarted")


class ProcessProbe(Protocol):
    """Tells which processes run; owned by the registry, implemented over /proc."""

    def start_marker(self, pid: int) -> str | None:
        """Return a marker that identifies the process (its start time), or None when it does not run."""


class ProcfsProbe:
    """Reads processes from /proc; the start time tells a reused pid from the agent's process."""

    def __init__(self, proc: Path = Path("/proc")) -> None:
        """Take the proc directory (replaceable in tests)."""
        self._proc = proc

    def start_marker(self, pid: int) -> str | None:
        """Return field 22 of the stat file, or None when the process is gone."""
        try:
            text = (self._proc / str(pid) / "stat").read_text(encoding="utf-8")
        except OSError:
            return None
        fields = text.rpartition(")")[2].split()
        # fields[0] is field 3 (state); the start time is field 22.
        return fields[19] if len(fields) > 19 else None

    def parent_of(self, pid: int) -> int | None:
        """Return the parent pid, or None when the process is gone."""
        try:
            text = (self._proc / str(pid) / "stat").read_text(encoding="utf-8")
        except OSError:
            return None
        fields = text.rpartition(")")[2].split()
        return int(fields[1]) if len(fields) > 1 else None

    def name_of(self, pid: int) -> str | None:
        """Return the command name of the process, or None when it is gone."""
        try:
            return (self._proc / str(pid) / "comm").read_text(encoding="utf-8").strip()
        except OSError:
            return None

    def agent_ancestor(self, start: int, names: Iterable[str]) -> int | None:
        """Return the nearest ancestor of `start` (itself excluded) whose command name is in `names`."""
        wanted = set(names)
        current = self.parent_of(start)
        while current is not None and current > 1:
            if self.name_of(current) in wanted:
                return current
            current = self.parent_of(current)
        return None


@dataclass(frozen=True)
class RegistryEntry:
    """One service held by one agent; `pid` and `marker` identify the process that holds it."""

    agent: str
    service: str
    since: str
    pid: int
    marker: str


class Registry:
    """A JSON file under a state directory outside git, changed under a file lock."""

    def __init__(self, directory: Path, probe: ProcessProbe, clock: "Clock") -> None:
        """Take the state directory, the process probe and the clock."""
        self._directory = directory
        self._probe = probe
        self._clock = clock

    @contextmanager
    def _locked(self) -> Iterator[None]:
        self._directory.mkdir(parents=True, exist_ok=True)
        with (self._directory / LOCK_FILE).open("a", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def _load(self) -> list[RegistryEntry]:
        path = self._directory / REGISTRY_FILE
        if not path.is_file():
            return []
        try:
            raw: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
            return [RegistryEntry(**item) for item in raw]
        except (json.JSONDecodeError, TypeError) as error:
            raise RegistryError(f"{path} is not a registry file: {error}") from error

    def _store(self, entries: list[RegistryEntry]) -> None:
        path = self._directory / REGISTRY_FILE
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps([asdict(entry) for entry in entries], indent=2), encoding="utf-8")
        os.replace(temporary, path)

    def _running(self, entries: list[RegistryEntry]) -> list[RegistryEntry]:
        return [entry for entry in entries if self._probe.start_marker(entry.pid) == entry.marker]

    def _live(self) -> list[RegistryEntry]:
        entries = self._load()
        live = self._running(entries)
        if len(live) != len(entries):
            self._store(live)
        return live

    def prune(self) -> list[RegistryEntry]:
        """Remove the entries of agents whose process no longer runs; return the removed ones."""
        with self._locked():
            entries = self._load()
            live = self._running(entries)
            removed = [entry for entry in entries if entry not in live]
            if removed:
                self._store(live)
            return removed

    def claim(self, agent: str, pid: int, services: Iterable[str]) -> None:
        """Record `agent` as the holder of the application services among `services`.

        Raises ServiceBusyError, and records nothing, when another running agent holds one of them.
        """
        marker = self._probe.start_marker(pid)
        if marker is None:
            raise RegistryError(f"the process {pid} of agent '{agent}' does not run")
        wanted = sorted(set(services) - SHARED_SERVICES)
        with self._locked():
            live = self._live()
            busy = {
                entry.service: entry for entry in live if entry.service in wanted and entry.agent != agent
            }
            if busy:
                raise ServiceBusyError(busy)
            mine = {entry.service for entry in live if entry.agent == agent}
            added = [
                RegistryEntry(agent, service, self._clock.now(), pid, marker)
                for service in wanted
                if service not in mine
            ]
            refreshed = [self._rebind(entry, agent, pid, marker) for entry in live]
            self._store(refreshed + added)

    @staticmethod
    def _rebind(entry: RegistryEntry, agent: str, pid: int, marker: str) -> RegistryEntry:
        if entry.agent != agent:
            return entry
        return RegistryEntry(entry.agent, entry.service, entry.since, pid, marker)

    def entries(self) -> list[RegistryEntry]:
        """Return the entries of the agents that still run (the others are removed first)."""
        with self._locked():
            return self._live()

    def release(self, agent: str) -> None:
        """Remove every entry of `agent`."""
        with self._locked():
            self._store([entry for entry in self._live() if entry.agent != agent])

    def clear(self) -> None:
        """Remove every entry (the stack is down)."""
        with self._locked():
            self._store([])

    def held_by_others(self, agent: str) -> list[RegistryEntry]:
        """Return the entries of other agents that still run."""
        return [entry for entry in self.entries() if entry.agent != agent]


class Clock(Protocol):
    """The time source of the registry."""

    def now(self) -> str:
        """Return the current time as an ISO 8601 string."""


class SystemClock:
    """The wall clock."""

    def now(self) -> str:
        """Return the local time to the second."""
        return datetime.now().astimezone().isoformat(timespec="seconds")
