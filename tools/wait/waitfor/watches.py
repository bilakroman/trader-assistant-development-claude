"""Watches of a process, a file and a probe command."""

from __future__ import annotations

from pathlib import Path

from waitfor.model import Event, Outcome, WaitError
from waitfor.ports import CommandRunner, FileSystem, ProcessTable
from waitfor.processes import ProcessTree
from waitfor.waiter import Observation

PROBE_TRUE = 0
PROBE_NOT_YET = 10
PROBE_OUTPUT_LINES = 5


class PidWatch:
    """A process ends (a zombie has ended too); progress is the CPU time and I/O of its process tree."""

    def __init__(self, pid: int, table: ProcessTable) -> None:
        """Wait for the process `pid` of `table`."""
        self._pid = pid
        self._table = table
        self._tree = ProcessTree([])
        self._seen = False

    def subject(self) -> str:
        """Return what is waited for."""
        return f"pid {self._pid}"

    def observe(self) -> Observation:
        """Look at the process table once; a pid that never existed is an error, not a finished process."""
        snapshot = self._table.snapshot()
        process = snapshot.get(self._pid)
        if process is None and not self._seen:
            raise WaitError(f"no process {self._pid}: a wrong pid, or it ended before the wait started")
        if process is None or process.is_zombie:
            return Observation((), Event(Outcome.DONE, "the process ended"))
        self._seen = True
        self._tree = snapshot.tree(self._pid)
        return Observation(self._tree.signature())

    def diagnosis(self) -> list[str]:
        """Return the process tree with CPU time, as the last look found it."""
        return ["process tree:", *self._tree.describe()]


class FileWatch:
    """A file comes into existence; progress comes only from `--log`."""

    def __init__(self, path: Path, files: FileSystem) -> None:
        """Wait for `path`."""
        self._path = path
        self._files = files

    def subject(self) -> str:
        """Return what is waited for."""
        return f"file {self._path}"

    def observe(self) -> Observation:
        """Look whether the file exists."""
        if self._files.exists(self._path):
            return Observation((), Event(Outcome.DONE, "the file exists"))
        return Observation(())

    def diagnosis(self) -> list[str]:
        """Return the missing file."""
        return [f"{self._path} does not exist"]


class ProbeWatch:
    """A command that answers: exit 0 true, exit 10 not yet, any other exit code an error ending the wait."""

    def __init__(
        self, arguments: list[str], runner: CommandRunner, timeout_s: float, output_is_progress: bool
    ) -> None:
        """Run `arguments`; with `output_is_progress` its standard output is the progress signature."""
        if not arguments:
            raise WaitError("probe needs a command after `--`")
        self._arguments = arguments
        self._runner = runner
        self._timeout_s = timeout_s
        self._output_is_progress = output_is_progress
        self._last_output: list[str] = []

    def subject(self) -> str:
        """Return what is waited for."""
        return "probe " + " ".join(self._arguments)

    def observe(self) -> Observation:
        """Run the probe once."""
        result = self._runner.run(self._arguments, self._timeout_s)
        self._last_output = [line for line in result.stdout.splitlines() if line.strip()][
            -PROBE_OUTPUT_LINES:
        ]
        if result.code == PROBE_TRUE:
            return Observation((), Event(Outcome.DONE, "the probe answered true (exit 0)"))
        if result.code != PROBE_NOT_YET:
            raise WaitError(
                f"the probe exited with {result.code} (only 0 true and 10 not yet are answers): "
                f"{result.last_error_line()}"
            )
        return Observation((result.stdout,) if self._output_is_progress else ())

    def diagnosis(self) -> list[str]:
        """Return the last lines the probe printed."""
        if not self._last_output:
            return ["the probe printed nothing"]
        return ["last output of the probe:"] + [f"  | {line}" for line in self._last_output]
