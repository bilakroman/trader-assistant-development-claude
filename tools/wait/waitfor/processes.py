"""Processes as the waits see them: a snapshot of the table, a process tree, the lineage of the tool."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

ZOMBIE_STATE = "Z"
DESCRIBED_PROCESSES = 20
COMMAND_WIDTH = 160
INDENT = "  "

Signature = tuple[object, ...]


@dataclass(frozen=True)
class ProcessInfo:
    """One process: identity, state, accumulated work and where it runs."""

    pid: int
    parent_pid: int
    state: str
    cpu_s: float
    io_bytes: int | None
    age_s: float
    working_directory: Path | None
    command: str
    input_pipes: frozenset[str] = frozenset()
    output_pipes: frozenset[str] = frozenset()

    @property
    def is_zombie(self) -> bool:
        """Return True when the process has ended and waits to be collected by its parent."""
        return self.state == ZOMBIE_STATE

    def is_under(self, directory: Path) -> bool:
        """Return True when the working directory is `directory` or inside it."""
        if self.working_directory is None:
            return False
        return self.working_directory == directory or directory in self.working_directory.parents

    def work(self) -> Signature:
        """Return the progress figures of this process."""
        return (self.pid, self.cpu_s, self.io_bytes)

    def describe(self) -> str:
        """Return one line: pid, state, CPU time, age and command line."""
        command = self.command if len(self.command) <= COMMAND_WIDTH else self.command[:COMMAND_WIDTH] + "..."
        return f"pid {self.pid} {self.state} cpu {self.cpu_s:.1f}s age {self.age_s:.0f}s: {command}"


class ProcessTree:
    """A process and its descendants, in depth-first order."""

    def __init__(self, members: list[tuple[int, ProcessInfo]]) -> None:
        """`members` are (depth, process) pairs, the root first."""
        self._members = members

    def signature(self) -> Signature:
        """Return the work of every member: it changes when any of them uses CPU or does I/O."""
        return tuple(process.work() for _, process in self._members)

    def pids(self) -> frozenset[int]:
        """Return the pid of every member."""
        return frozenset(process.pid for _, process in self._members)

    def describe(self) -> list[str]:
        """Return one line per member, indented by depth, at most DESCRIBED_PROCESSES lines."""
        lines = [f"{INDENT * depth}{process.describe()}" for depth, process in self._members]
        if len(lines) > DESCRIBED_PROCESSES:
            hidden = len(lines) - DESCRIBED_PROCESSES
            lines = lines[:DESCRIBED_PROCESSES] + [f"... {hidden} more processes"]
        return lines


class ProcessSnapshot:
    """The process table at one moment."""

    def __init__(self, processes: Iterable[ProcessInfo]) -> None:
        """Index `processes` by pid."""
        self._by_pid: Mapping[int, ProcessInfo] = {process.pid: process for process in processes}

    def get(self, pid: int) -> ProcessInfo | None:
        """Return the process `pid`, None when it does not exist."""
        return self._by_pid.get(pid)

    def tree(self, root: int) -> ProcessTree:
        """Return `root` and its descendants; an empty tree when `root` does not exist."""
        children: dict[int, list[ProcessInfo]] = {}
        for process in self._by_pid.values():
            children.setdefault(process.parent_pid, []).append(process)
        members: list[tuple[int, ProcessInfo]] = []
        start = self._by_pid.get(root)
        pending = [(0, start)] if start is not None else []
        while pending:
            depth, process = pending.pop()
            members.append((depth, process))
            below = sorted(children.get(process.pid, []), key=lambda child: child.pid, reverse=True)
            pending.extend((depth + 1, child) for child in below)
        return ProcessTree(members)

    def lineage(self, pid: int) -> frozenset[int]:
        """Return `pid` and all its ancestors."""
        found: set[int] = set()
        current: int | None = pid
        while current is not None and current > 0 and current not in found:
            found.add(current)
            process = self._by_pid.get(current)
            current = process.parent_pid if process is not None else None
        return frozenset(found)

    def output_pipeline(self, pid: int) -> frozenset[int]:
        """Return the processes of the pipeline that reads the output of `pid`.

        These are the processes that hold the read end of its standard output or error, those that read the
        output of these, and so on, each with its ancestors and descendants. The ancestors of `pid` are never
        taken for readers: what else they started is no part of the pipeline.
        """
        ancestors = self.lineage(pid)
        source = self._by_pid.get(pid)
        pipes = list(source.output_pipes) if source is not None else []
        readers: set[int] = set()
        while pipes:
            pipe = pipes.pop()
            for process in self._by_pid.values():
                if pipe in process.input_pipes and process.pid not in ancestors | readers:
                    readers.add(process.pid)
                    pipes.extend(process.output_pipes)
        members: set[int] = set()
        for reader in readers:
            members |= self.lineage(reader) | self.tree(reader).pids()
        return frozenset(members)

    def under(self, directory: Path, excluded: frozenset[int]) -> list[ProcessInfo]:
        """Return the live processes whose working directory is under `directory`, except `excluded`."""
        return sorted(
            (
                process
                for process in self._by_pid.values()
                if process.pid not in excluded and not process.is_zombie and process.is_under(directory)
            ),
            key=lambda process: process.pid,
        )

    def alive(self, pids: Iterable[int]) -> list[int]:
        """Return those of `pids` that still exist and are not zombies."""
        return [
            pid for pid in pids if (process := self._by_pid.get(pid)) is not None and not process.is_zombie
        ]
