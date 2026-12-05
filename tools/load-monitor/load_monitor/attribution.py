"""Names the load that the agents cause: their heaviest processes and containers."""

from __future__ import annotations

from pathlib import Path

from load_monitor.model import LoadMonitorError
from load_monitor.ports import ContainerInfo, ContainerSource, ProcessInfo, ProcessSource

LISTED_COUNT = 5
COMMAND_WIDTH = 80
FALLBACK = (
    "cannot be told apart: the choice of whom to pause is by the complexity and duration of the agents' tasks"
)
CONTAINER_PROJECT_PREFIX = "ta-"


class AgentScope:
    """Decides whether a process or a container belongs to the agents."""

    def __init__(self, roots: tuple[Path, ...], compose_project: str) -> None:
        """Own the processes under `roots` and the containers of the agents' Compose projects."""
        self._roots = roots
        self._compose_project = compose_project

    def owns_process(self, process: ProcessInfo) -> bool:
        """Return True when the process works under one of the roots."""
        return self._under_roots(process.working_directory)

    def owns_container(self, container: ContainerInfo) -> bool:
        """Return True for a `ta-` project, the working project, or a directory under the roots."""
        project = container.compose_project
        if project and (project.startswith(CONTAINER_PROJECT_PREFIX) or project == self._compose_project):
            return True
        return self._under_roots(container.working_directory)

    def _under_roots(self, directory: Path | None) -> bool:
        if directory is None:
            return False
        return any(directory == root or root in directory.parents for root in self._roots)


class HeavyReport:
    """Text that lists the agents' heaviest processes and containers, with a stated fallback."""

    def __init__(
        self,
        processes: ProcessSource,
        containers: ContainerSource,
        scope: AgentScope,
        excluded_pids: frozenset[int] = frozenset(),
    ) -> None:
        """Read through the two sources; `scope` picks the agents' share; `excluded_pids` are never listed."""
        self._excluded_pids = excluded_pids
        self._processes = processes
        self._containers = containers
        self._scope = scope

    def lines(self) -> list[str]:
        """Return the report lines."""
        return self._process_lines() + self._container_lines()

    def _process_lines(self) -> list[str]:
        try:
            processes = self._processes.processes()
        except LoadMonitorError as error:
            return [f"agent processes: {FALLBACK} ({error})"]
        if processes and all(item.working_directory is None for item in processes):
            return [f"agent processes: {FALLBACK} (working directories are not readable)"]
        mine = sorted(
            (
                item
                for item in processes
                if item.pid not in self._excluded_pids and self._scope.owns_process(item)
            ),
            key=self._process_cpu,
        )
        if not mine:
            return ["agent processes: none found under the agents' roots"]
        return ["agent processes by CPU:"] + [
            f"  pid {item.pid}  {item.cpu_percent:.1f}%  {item.command[:COMMAND_WIDTH]}"
            for item in mine[:LISTED_COUNT]
        ]

    def _container_lines(self) -> list[str]:
        try:
            containers = self._containers.containers()
        except LoadMonitorError as error:
            return [f"agent containers: {FALLBACK} ({error})"]
        mine = sorted(
            (item for item in containers if self._scope.owns_container(item)), key=self._container_cpu
        )
        if not mine:
            return ["agent containers: none found"]
        return ["agent containers by CPU:"] + [
            f"  {item.name}  {item.cpu_percent:.1f}%  project {item.compose_project or '-'}"
            for item in mine[:LISTED_COUNT]
        ]

    @staticmethod
    def _process_cpu(item: ProcessInfo) -> float:
        return -item.cpu_percent

    @staticmethod
    def _container_cpu(item: ContainerInfo) -> float:
        return -item.cpu_percent
