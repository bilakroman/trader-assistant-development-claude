"""One OS process per run, started with `multiprocessing`."""

from __future__ import annotations

import multiprocessing
import uuid
from dataclasses import dataclass
from multiprocessing.process import BaseProcess

from adapters.shared_event_counter import SharedEventCounter
from adapters.shared_flag import SharedFlag
from application.errors import CapacityReachedError, RunLaunchError
from application.event_metrics import EventMetrics
from application.run_launcher import RunLauncher, RunReport, RunStatus
from application.run_worker import RunWorker
from domain.run import Run

FORCE_KILL_WAIT_S = 2.0


class _RunProcessEntry:
    """Picklable target of the child process."""

    def __init__(
        self, worker: RunWorker, run: Run, stop: SharedFlag, ready: SharedFlag, metrics: EventMetrics
    ) -> None:
        self._worker = worker
        self._run = run
        self._stop = stop
        self._ready = ready
        self._metrics = metrics

    def __call__(self) -> None:
        """Execute the run in the child."""
        self._worker.execute(self._run, self._stop, self._ready, self._metrics)


@dataclass(frozen=True)
class _RunProcess:
    process: BaseProcess
    stop: SharedFlag
    ready: SharedFlag


class ProcessRunLauncher(RunLauncher):
    """Runs the worker of each run in a spawned child process; at most `max_live_runs` at a time."""

    def __init__(self, worker: RunWorker, max_live_runs: int) -> None:
        """Receive the worker that executes a run and the capacity."""
        self._worker = worker
        self._max_live_runs = max_live_runs
        self._context = multiprocessing.get_context("spawn")
        self._events = SharedEventCounter(self._context.Value("q", 0))
        self._processes: dict[uuid.UUID, _RunProcess] = {}

    @property
    def events(self) -> SharedEventCounter:
        """Counter of the events published by the runs."""
        return self._events

    def launch(self, run: Run) -> None:
        """Start the child process; refuse when the capacity is used."""
        if self._alive_count() >= self._max_live_runs:
            raise CapacityReachedError(f"capacity of {self._max_live_runs} live run(s) reached")
        stop = SharedFlag(self._context.Event())
        ready = SharedFlag(self._context.Event())
        process = self._context.Process(
            target=_RunProcessEntry(self._worker, run, stop, ready, self._events),
            name=f"run-{run.run_id}",
            daemon=True,
        )
        try:
            process.start()
        except OSError as error:
            raise RunLaunchError(f"cannot start the run process: {error}") from error
        self._processes[run.run_id] = _RunProcess(process, stop, ready)

    def report(self, run_id: uuid.UUID) -> RunReport:
        """Describe the child: starting, consuming or exited (with exit code)."""
        entry = self._processes.get(run_id)
        if entry is None:
            return RunReport(RunStatus.NOT_LAUNCHED)
        if not entry.process.is_alive():
            return RunReport(RunStatus.EXITED, entry.process.exitcode)
        return RunReport(RunStatus.CONSUMING if entry.ready.is_set() else RunStatus.STARTING)

    def stop(self, run_id: uuid.UUID, timeout_s: float) -> None:
        """Ask the child to stop, wait, then terminate and finally kill it; free its capacity."""
        entry = self._processes.pop(run_id, None)
        if entry is None:
            return
        entry.stop.set()
        entry.process.join(timeout_s)
        if entry.process.is_alive():
            entry.process.terminate()
            entry.process.join(FORCE_KILL_WAIT_S)
        if entry.process.is_alive():
            entry.process.kill()
            entry.process.join(FORCE_KILL_WAIT_S)

    def release(self, run_id: uuid.UUID) -> None:
        """Reap a child that already ended."""
        entry = self._processes.pop(run_id, None)
        if entry is not None:
            entry.process.join(0)

    def _alive_count(self) -> int:
        return sum(1 for entry in self._processes.values() if entry.process.is_alive())
