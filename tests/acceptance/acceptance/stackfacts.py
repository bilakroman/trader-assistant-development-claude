"""Interpretation of the stack facts collected by the orchestrator: events, inspection, measurements."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from acceptance.jsontypes import JsonObject

SERVICE_LABEL = "com.docker.compose.service"
HEALTHY_ACTION = "health_status: healthy"
START_ACTION = "start"
DIE_ACTION = "die"
BYTES_PER_MIB = 1024 * 1024
NANO_CPUS_PER_CPU = 1_000_000_000
DOCKER_SOCKET_MARKER = "docker.sock"


class StartupTimeline:
    """The container events recorded while `make up` ran."""

    def __init__(self, events: list[JsonObject]) -> None:
        """Use events as printed by `docker events --format '{{json .}}'`."""
        self._events = events

    def first_start(self, service: str) -> int | None:
        """Nanosecond timestamp of the first start of a service."""
        return self._first(service, START_ACTION, lambda event: True)

    def ready_time(self, service: str) -> int | None:
        """When a dependency became ready: first healthy report, or the exit with code 0 of a one-shot job."""
        healthy = self._first(service, HEALTHY_ACTION, lambda event: True)
        if healthy is not None:
            return healthy
        return self._first(
            service, DIE_ACTION, lambda event: event["Actor"]["Attributes"].get("exitCode") == "0"
        )

    def _first(self, service: str, action: str, accept: Callable[[JsonObject], bool]) -> int | None:
        times = [
            int(event["timeNano"])
            for event in self._events
            if event.get("Action") == action
            and event["Actor"]["Attributes"].get(SERVICE_LABEL) == service
            and accept(event)
        ]
        return min(times) if times else None


@dataclass(frozen=True)
class ContainerView:
    """The parts of `docker inspect` the checks need."""

    service: str
    document: JsonObject

    @property
    def published_ports(self) -> list[tuple[str, str]]:
        """(host ip, host port) of every port published to the host."""
        published: list[tuple[str, str]] = []
        ports = self.document["NetworkSettings"].get("Ports") or {}
        for bindings in ports.values():
            for binding in bindings or []:
                published.append((binding["HostIp"], binding["HostPort"]))
        for bindings in (self.document["HostConfig"].get("PortBindings") or {}).values():
            for binding in bindings or []:
                published.append((binding.get("HostIp", ""), binding["HostPort"]))
        return published

    @property
    def configured_user(self) -> str:
        """The user the image or the compose file configures."""
        return str(self.document["Config"].get("User") or "")

    @property
    def running(self) -> bool:
        """Whether the container is running."""
        return bool(self.document["State"]["Running"])

    @property
    def main_process_id(self) -> int:
        """Host process id of the main process (0 when not running)."""
        return int(self.document["State"]["Pid"])

    @property
    def memory_limit_mib(self) -> float:
        """Configured memory limit in MiB (0 means unlimited)."""
        return int(self.document["HostConfig"]["Memory"]) / BYTES_PER_MIB

    @property
    def cpu_limit(self) -> float:
        """Configured CPU limit in CPUs (0 means unlimited)."""
        return int(self.document["HostConfig"]["NanoCpus"]) / NANO_CPUS_PER_CPU

    @property
    def mounts_docker_socket(self) -> bool:
        """Whether any mount or bind refers to the Docker socket."""
        return DOCKER_SOCKET_MARKER in json.dumps(
            [self.document.get("Mounts"), self.document["HostConfig"].get("Binds")]
        )


class StackInspection:
    """`docker inspect` of every container of the project."""

    def __init__(self, documents: list[JsonObject]) -> None:
        """Index the inspect documents by compose service."""
        self.containers = {
            document["Config"]["Labels"][SERVICE_LABEL]: ContainerView(
                document["Config"]["Labels"][SERVICE_LABEL], document
            )
            for document in documents
        }


@dataclass(frozen=True)
class ProcessRow:
    """One row of `docker top -eo uid,pid,comm`."""

    uid: int
    pid: int
    command: str


class ProcessList:
    """Parsed output of `docker top`."""

    def __init__(self, text: str) -> None:
        """Parse the output including its header line."""
        self.rows = []
        for line in text.splitlines()[1:]:
            parts = line.split(None, 2)
            if len(parts) == 3 and parts[0].isdigit():
                self.rows.append(ProcessRow(int(parts[0]), int(parts[1]), parts[2]))


@dataclass(frozen=True)
class MeasureRow:
    """One container row of the `make measure` table."""

    name: str
    memory_max_mib: float | None
    memory_limit_mib: float
    cpu_limit: float


class MeasureTable:
    """The markdown table printed by `make measure`."""

    def __init__(self, text: str) -> None:
        """Parse the table; non-table lines are ignored."""
        self.rows: list[MeasureRow] = []
        for line in text.splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) != 7 or not re.search(r"-\d+$", cells[0]):
                continue
            self.rows.append(MeasureRow(cells[0], self._number(cells[2]), float(cells[3]), float(cells[6])))

    def row_for(self, service: str) -> MeasureRow | None:
        """The row of a compose service."""
        return next((row for row in self.rows if re.search(rf"-{re.escape(service)}-\d+$", row.name)), None)

    @staticmethod
    def _number(cell: str) -> float | None:
        return None if cell == "-" else float(cell)
