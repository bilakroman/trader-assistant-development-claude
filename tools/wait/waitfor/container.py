"""Watch of a container: it exits, and its exit code is the result."""

from __future__ import annotations

from dataclasses import dataclass

from waitfor.answers import JsonObject
from waitfor.model import Event, Outcome, WaitError
from waitfor.ports import CgroupSource, CommandRunner, ProcessTable
from waitfor.processes import ProcessTree, Signature
from waitfor.waiter import Observation

COMMAND_TIMEOUT_S = 60.0
ENDED_STATES = ("exited", "dead")


@dataclass(frozen=True)
class ContainerState:
    """The state part of `docker inspect`."""

    status: str
    exit_code: int
    pid: int

    def event(self) -> Event | None:
        """Return the event once the container has exited: done for exit code 0, failed otherwise."""
        if self.status not in ENDED_STATES:
            return None
        detail = f"the container {self.status} with exit code {self.exit_code}"
        return Event(Outcome.DONE if self.exit_code == 0 else Outcome.FAILED, detail)


class ContainerInspector:
    """Reads the state of a container with `docker inspect`."""

    def __init__(self, runner: CommandRunner, name: str) -> None:
        """Inspect the container `name`."""
        self._runner = runner
        self._name = name

    def state(self) -> ContainerState:
        """Return the state; raise WaitError when the container does not exist or the answer is unreadable."""
        arguments = ["docker", "inspect", "--type", "container", "--format", "{{json .State}}", self._name]
        result = self._runner.run(arguments, COMMAND_TIMEOUT_S)
        if result.code != 0:
            raise WaitError(
                f"docker inspect {self._name} exited with {result.code}: {result.last_error_line()}"
            )
        state = JsonObject.parse(result.stdout, f"container {self._name}")
        return ContainerState(state.text("Status"), state.integer("ExitCode"), state.integer("Pid"))


class ContainerWatch:
    """A container exits; progress is the CPU and I/O of its control group (else its process tree)."""

    def __init__(
        self, name: str, inspector: ContainerInspector, cgroups: CgroupSource, table: ProcessTable
    ) -> None:
        """Wait for the container `name`."""
        self._name = name
        self._inspector = inspector
        self._cgroups = cgroups
        self._table = table
        self._status = "unknown"
        self._tree = ProcessTree([])

    def subject(self) -> str:
        """Return what is waited for."""
        return f"container {self._name}"

    def observe(self) -> Observation:
        """Inspect the container once."""
        state = self._inspector.state()
        self._status = state.status
        event = state.event()
        if event is not None:
            return Observation((state.status,), event)
        return Observation((state.status, *self._usage(state.pid)))

    def diagnosis(self) -> list[str]:
        """Return the status and the process tree of the container."""
        return [f"container status {self._status}", "process tree:", *self._tree.describe()]

    def _usage(self, pid: int) -> Signature:
        self._tree = self._table.snapshot().tree(pid) if pid > 0 else ProcessTree([])
        usage = self._cgroups.usage(pid) if pid > 0 else None
        return usage if usage is not None else self._tree.signature()
