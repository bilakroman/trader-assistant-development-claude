"""One OS process per run, started with `multiprocessing`."""

from __future__ import annotations

import multiprocessing
import threading
from multiprocessing.process import BaseProcess

from adapters.shared_flag import SharedFlag
from application.run_launcher import RunLauncher, RunReport, RunStatus
from application.run_worker import RunWorker
from domain.run import Run

FORCE_KILL_WAIT_S = 2.0


class _RunProcessEntry:
    """Picklable target of the child process."""

    def __init__(self, worker: RunWorker, run: Run, stop: SharedFlag, ready: SharedFlag) -> None:
        self._worker = worker
        self._run = run
        self._stop = stop
        self._ready = ready

    def __call__(self) -> None:
        """Execute the run in the child."""
        self._worker.execute(self._run, self._stop, self._ready)


class ProcessRunLauncher(RunLauncher):
    """Runs the worker in a spawned child process."""

    def __init__(self, worker: RunWorker) -> None:
        """Receive the worker that executes the run."""
        self._worker = worker
        self._context = multiprocessing.get_context("spawn")
        self._stop = SharedFlag(self._context.Event())
        self._ready = SharedFlag(self._context.Event())
        self._process: BaseProcess | None = None
        self._lock = threading.Lock()

    def launch(self, run: Run) -> None:
        """Start the child process."""
        process = self._context.Process(
            target=_RunProcessEntry(self._worker, run, self._stop, self._ready), name=f"run-{run.run_id}"
        )
        process.start()
        self._process = process

    def report(self) -> RunReport:
        """Describe the child: starting, consuming or exited (with exit code)."""
        with self._lock:
            process = self._process
            if process is None:
                return RunReport(RunStatus.NOT_LAUNCHED)
            if not process.is_alive():
                return RunReport(RunStatus.EXITED, process.exitcode)
            status = RunStatus.CONSUMING if self._ready.is_set() else RunStatus.STARTING
            return RunReport(status)

    def stop(self, timeout_s: float) -> None:
        """Ask the child to stop, wait, then terminate and finally kill it."""
        process = self._process
        if process is None:
            return
        self._stop.set()
        process.join(timeout_s)
        if process.is_alive():
            process.terminate()
            process.join(FORCE_KILL_WAIT_S)
        if process.is_alive():
            process.kill()
            process.join(FORCE_KILL_WAIT_S)
