"""Leftover processes of an agent: processes whose working directory is under the agent's worktree."""

from __future__ import annotations

import signal
from pathlib import Path

from waitfor.model import Outcome, Result
from waitfor.ports import Clock, ProcessTable
from waitfor.processes import ProcessInfo

GRACE_S = 5.0
KILL_SETTLE_S = 1.0
CHECK_STEP_S = 0.2


class Sweep:
    """Lists, and on request ends by pid, the processes under a directory.

    Never the tool, its ancestors or the processes that read its output (`sweep ... | tail`).

    Processes are found by their working directory (/proc/<pid>/cwd), never by command-line text.
    """

    def __init__(self, directory: Path, table: ProcessTable, clock: Clock, own_pid: int) -> None:
        """Sweep `directory` (absolute, resolved); `own_pid` is the pid of this tool."""
        self._directory = directory
        self._table = table
        self._clock = clock
        self._own_pid = own_pid

    def subject(self) -> str:
        """Return what is swept."""
        return f"sweep {self._directory}"

    def report(self) -> Result:
        """Return done when no process is left, leftovers (with the list) otherwise."""
        found = self._leftovers()
        if not found:
            return Result(Outcome.DONE, self.subject(), "no processes left")
        return Result(
            Outcome.LEFTOVERS,
            self.subject(),
            f"{len(found)} processes left",
            diagnosis=tuple(process.describe() for process in found),
        )

    def kill(self) -> Result:
        """End the leftovers by pid: TERM, then KILL after a grace period; error when one survives."""
        found = self._leftovers()
        if not found:
            return Result(Outcome.DONE, self.subject(), "no processes left")
        described = tuple(process.describe() for process in found)
        pids = [process.pid for process in found]
        for pid in pids:
            self._table.send(pid, signal.SIGTERM)
        remaining = self._wait_until_gone(pids, GRACE_S)
        killed = list(remaining)
        for pid in killed:
            self._table.send(pid, signal.SIGKILL)
        survivors = self._wait_until_gone(killed, KILL_SETTLE_S)
        if survivors:
            return Result(
                Outcome.ERROR, self.subject(), f"processes survived SIGKILL: {survivors}", diagnosis=described
            )
        detail = f"{len(pids)} processes ended ({len(pids) - len(killed)} by TERM, {len(killed)} by KILL)"
        return Result(Outcome.DONE, self.subject(), detail, diagnosis=described)

    def _leftovers(self) -> list[ProcessInfo]:
        snapshot = self._table.snapshot()
        excluded = snapshot.lineage(self._own_pid) | snapshot.output_pipeline(self._own_pid)
        return snapshot.under(self._directory, excluded)

    def _wait_until_gone(self, pids: list[int], limit_s: float) -> list[int]:
        started = self._clock.now()
        alive = self._table.snapshot().alive(pids)
        while alive and self._clock.now() - started < limit_s:
            self._clock.sleep(CHECK_STEP_S)
            alive = self._table.snapshot().alive(pids)
        return alive
