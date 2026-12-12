"""What `make dev-up` checks before it starts anything: memory, secrets and log driver of the selection."""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MIB = 1024 * 1024
KIB = 1024
# The driver of every dev container: gelf needs the listener of the observability; without it every second
# line is lost from `docker logs` (CR-T-I7-02-1); deploy/compose.dev.yaml sets this driver for every service.
DEV_LOG_DRIVER = "local"


class PreflightError(ValueError):
    """The input cannot be judged (malformed configuration or meminfo)."""


@dataclass(frozen=True)
class SelectedService:
    """One service that `docker compose up` will start, with its memory limit and its secret files."""

    name: str
    memory_limit_bytes: int
    secret_files: tuple[Path, ...]
    log_driver: str | None = None


class ComposeSelection:
    """The services of a rendered `docker compose config --format json` (named ones and dependencies)."""

    def __init__(self, services: list[SelectedService]) -> None:
        """Keep the services in name order."""
        self._services = tuple(sorted(services, key=lambda service: service.name))

    @classmethod
    def from_config(cls, config: dict[str, Any]) -> "ComposeSelection":
        """Read the services; every service must carry a memory limit (the containers table, AC-I6-11)."""
        services = config.get("services")
        if not isinstance(services, dict) or not services:
            raise PreflightError("the compose configuration has no services")
        secret_files = cls._secret_files(config.get("secrets") or {})
        return cls([cls._service(name, body, secret_files) for name, body in services.items()])

    @staticmethod
    def _secret_files(secrets: dict[str, Any]) -> dict[str, Path]:
        return {name: Path(body["file"]) for name, body in secrets.items() if "file" in body}

    @staticmethod
    def _service(name: str, body: dict[str, Any], secret_files: dict[str, Path]) -> SelectedService:
        limit = body.get("mem_limit")
        if limit is None or not str(limit).isdigit():
            raise PreflightError(f"service '{name}' has no memory limit in bytes (mem_limit={limit!r})")
        sources = [entry["source"] for entry in body.get("secrets") or []]
        files = tuple(secret_files[source] for source in sources if source in secret_files)
        driver = (body.get("logging") or {}).get("driver")
        return SelectedService(name, int(str(limit)), files, driver)

    def names(self) -> list[str]:
        """Return the service names, sorted."""
        return [service.name for service in self._services]

    def memory_limit_mib(self) -> int:
        """Return the sum of the memory limits, in MiB (rounded up)."""
        total = sum(service.memory_limit_bytes for service in self._services)
        return -(-total // MIB)

    def without(self, names: Iterable[str]) -> "ComposeSelection":
        """Return the selection without the services in `names`."""
        left_out = set(names)
        return ComposeSelection([service for service in self._services if service.name not in left_out])

    def services_without_log_driver(self, driver: str) -> list[str]:
        """Return the names of the services whose log driver is not `driver`, sorted."""
        return [service.name for service in self._services if service.log_driver != driver]

    def missing_secret_files(self) -> list[Path]:
        """Return the secret files that a selected service mounts and that do not exist, without repeats."""
        files = {file for service in self._services for file in service.secret_files}
        return sorted(file for file in files if not file.is_file())


class MemInfo:
    """The memory of the host as /proc/meminfo reports it."""

    def __init__(self, available_mib: int) -> None:
        """Keep MemAvailable in MiB."""
        self._available_mib = available_mib

    @classmethod
    def parse(cls, text: str) -> "MemInfo":
        """Read the line `MemAvailable: <n> kB`."""
        for line in text.splitlines():
            key, _, value = line.partition(":")
            fields = value.split()
            if key == "MemAvailable" and len(fields) == 2 and fields[0].isdigit() and fields[1] == "kB":
                return cls(int(fields[0]) * KIB // MIB)
        raise PreflightError("meminfo has no line 'MemAvailable: <n> kB'")

    def available_mib(self) -> int:
        """MemAvailable in MiB."""
        return self._available_mib


class MemoryBudget:
    """The limits of what starts must fit in MemAvailable minus a margin (docs/design-i6.md, "Resources").

    What already runs is not part of the request: MemAvailable lacks its memory already (TD-16).
    """

    def __init__(self, margin_mib: int) -> None:
        """Fail fast on a negative margin."""
        if margin_mib < 0:
            raise PreflightError(f"the memory margin must not be negative: {margin_mib}")
        self._margin_mib = margin_mib

    def margin_mib(self) -> int:
        """Return the margin in MiB."""
        return self._margin_mib

    def fits(self, selection: ComposeSelection, memory: MemInfo) -> bool:
        """Tell whether the sum of the limits is at most MemAvailable minus the margin.

        A selection that asks for no memory always fits, also on a host already below the margin.
        """
        requested = selection.memory_limit_mib()
        return requested == 0 or requested <= memory.available_mib() - self._margin_mib
