"""Adapters to the host: clock, /proc, commands, files, control groups and signals."""

from __future__ import annotations

import os
import signal
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from types import FrameType

from waitfor.model import WaitError
from waitfor.ports import EXIT_COMMAND_NOT_FOUND, CommandResult
from waitfor.processes import ProcessInfo, ProcessSnapshot

PROC = Path("/proc")
CGROUP_ROOT = Path("/sys/fs/cgroup")
DELETED_SUFFIX = " (deleted)"
TAIL_BYTES = 65536
# Fields of /proc/<pid>/stat after the command name, counted from the state (field 3 of proc(5)).
STATE_INDEX = 0
PARENT_INDEX = 1
CPU_INDEXES = (11, 12, 13, 14)
START_INDEX = 19
IO_FIELDS = ("rchar", "wchar")
CPU_USAGE_FIELD = "usage_usec"
IO_BYTE_FIELDS = ("rbytes", "wbytes")
UNIFIED_HIERARCHY_PREFIX = "0::"
PIPE_PREFIX = "pipe:"
FLAGS_FIELD = "flags:"
OUTPUT_DESCRIPTORS = ("1", "2")


class SignalInterruptError(WaitError):
    """SIGTERM or SIGINT ended the wait."""


class SystemClock:
    """The real clock."""

    def now(self) -> float:
        """Return monotonic seconds."""
        return time.monotonic()

    def wall(self) -> datetime:
        """Return the current UTC time."""
        return datetime.now(UTC)

    def sleep(self, seconds: float) -> None:
        """Wait for `seconds`."""
        time.sleep(max(seconds, 0.0))


class SignalGuard:
    """Turns SIGTERM and SIGINT into a SignalInterruptError, so that the tool still prints its one result."""

    def install(self) -> None:
        """Install the handlers."""
        for number in (signal.SIGTERM, signal.SIGINT):
            signal.signal(number, self._handle)

    @staticmethod
    def _handle(number: int, frame: FrameType | None) -> None:
        raise SignalInterruptError(f"interrupted by signal {signal.Signals(number).name}")


class ProcProcessTable:
    """The process table read from /proc; signals sent by pid."""

    def __init__(self) -> None:
        """Read the clock tick of the kernel once."""
        self._ticks_per_s = float(os.sysconf("SC_CLK_TCK"))

    def snapshot(self) -> ProcessSnapshot:
        """Return the processes that run now; processes that end while they are read are left out."""
        uptime = self._uptime()
        processes = []
        for entry in PROC.iterdir():
            if not entry.name.isdecimal():
                continue
            process = self._process(int(entry.name), entry, uptime)
            if process is not None:
                processes.append(process)
        return ProcessSnapshot(processes)

    def send(self, pid: int, signal_number: int) -> None:
        """Send `signal_number` to `pid`; a process that has gone is not an error."""
        try:
            os.kill(pid, signal_number)
        except ProcessLookupError:
            return
        except OSError as error:
            raise WaitError(f"cannot signal process {pid}: {error}") from error

    def _process(self, pid: int, entry: Path, uptime: float) -> ProcessInfo | None:
        try:
            stat = (entry / "stat").read_text(encoding="ascii", errors="replace")
            raw_command = (entry / "cmdline").read_bytes()
        except OSError:
            return None
        name = stat[stat.find("(") + 1 : stat.rfind(")")]
        fields = stat.rpartition(")")[2].split()
        if len(fields) <= START_INDEX:
            return None
        command = " ".join(part for part in raw_command.decode(errors="replace").split("\0") if part)
        input_pipes, output_pipes = self._pipes(entry)
        return ProcessInfo(
            pid=pid,
            parent_pid=int(fields[PARENT_INDEX]),
            state=fields[STATE_INDEX],
            cpu_s=sum(int(fields[index]) for index in CPU_INDEXES) / self._ticks_per_s,
            io_bytes=self._io(entry),
            age_s=max(uptime - int(fields[START_INDEX]) / self._ticks_per_s, 0.0),
            working_directory=self._cwd(entry),
            command=command or f"[{name}]",
            input_pipes=input_pipes,
            output_pipes=output_pipes,
        )

    def _pipes(self, entry: Path) -> tuple[frozenset[str], frozenset[str]]:
        """Return the pipes held for reading, and those that are written to as standard output or error."""
        inputs: set[str] = set()
        outputs: set[str] = set()
        try:
            descriptors = os.listdir(entry / "fd")
        except OSError:
            return frozenset(), frozenset()
        for descriptor in descriptors:
            try:
                target = os.readlink(entry / "fd" / descriptor)
                if not target.startswith(PIPE_PREFIX):
                    continue
                access = self._access_mode(entry / "fdinfo" / descriptor)
            except (OSError, ValueError):
                continue
            if access == os.O_RDONLY:
                inputs.add(target)
            elif descriptor in OUTPUT_DESCRIPTORS:
                outputs.add(target)
        return frozenset(inputs), frozenset(outputs)

    @staticmethod
    def _access_mode(info: Path) -> int:
        for line in info.read_text(encoding="ascii").splitlines():
            if line.startswith(FLAGS_FIELD):
                return int(line.removeprefix(FLAGS_FIELD), 8) & os.O_ACCMODE
        raise ValueError(f"{info} has no flags")

    @staticmethod
    def _io(entry: Path) -> int | None:
        try:
            text = (entry / "io").read_text(encoding="ascii")
        except OSError:
            return None
        values = dict(line.split(":", 1) for line in text.splitlines() if ":" in line)
        return sum(int(values[field]) for field in IO_FIELDS if field in values)

    @staticmethod
    def _cwd(entry: Path) -> Path | None:
        try:
            target = os.readlink(entry / "cwd")
        except OSError:
            return None
        return Path(target.removesuffix(DELETED_SUFFIX))

    @staticmethod
    def _uptime() -> float:
        try:
            return float((PROC / "uptime").read_text(encoding="ascii").split()[0])
        except (OSError, ValueError, IndexError) as error:
            raise WaitError(f"cannot read /proc/uptime: {error}") from error


class SubprocessRunner:
    """Runs argument vectors without a shell."""

    def run(self, arguments: list[str], timeout_s: float) -> CommandResult:
        """Return the result; a missing program gives 127; raise WaitError when the timeout passes."""
        try:
            done = subprocess.run(  # noqa: S603 - argument vector, no shell
                arguments,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise WaitError(f"{arguments[0]} did not answer within {timeout_s:g} s") from error
        except OSError as error:
            return CommandResult(EXIT_COMMAND_NOT_FOUND, "", f"{arguments[0]}: {error.strerror}")
        return CommandResult(done.returncode, done.stdout, done.stderr)


class LocalFiles:
    """Files of this machine."""

    def exists(self, path: Path) -> bool:
        """Return True when `path` exists."""
        return path.exists()

    def size(self, path: Path) -> int | None:
        """Return the size of `path`, None when it does not exist."""
        try:
            return path.stat().st_size
        except OSError:
            return None

    def tail(self, path: Path, count: int) -> list[str]:
        """Return the last `count` lines of `path`."""
        try:
            with path.open("rb") as handle:
                handle.seek(0, os.SEEK_END)
                handle.seek(max(handle.tell() - TAIL_BYTES, 0))
                text = handle.read().decode(errors="replace")
        except OSError:
            return []
        return text.splitlines()[-count:]


class CgroupFiles:
    """CPU and I/O counters of the cgroup v2 group of a process."""

    def usage(self, pid: int) -> tuple[int, int] | None:
        """Return (CPU microseconds, read + written bytes); None when the files cannot be read."""
        try:
            lines = (PROC / str(pid) / "cgroup").read_text(encoding="ascii").splitlines()
            group = next(
                line.removeprefix(UNIFIED_HIERARCHY_PREFIX)
                for line in lines
                if line.startswith(UNIFIED_HIERARCHY_PREFIX)
            )
            directory = CGROUP_ROOT / group.lstrip("/")
            cpu = self._cpu((directory / "cpu.stat").read_text(encoding="ascii"))
            io = self._io((directory / "io.stat").read_text(encoding="ascii"))
        except (OSError, StopIteration, ValueError):
            return None
        return (cpu, io)

    @staticmethod
    def _cpu(text: str) -> int:
        for line in text.splitlines():
            key, _, value = line.partition(" ")
            if key == CPU_USAGE_FIELD:
                return int(value)
        raise ValueError("cpu.stat has no usage_usec")

    @staticmethod
    def _io(text: str) -> int:
        total = 0
        for word in text.split():
            key, _, value = word.partition("=")
            if key in IO_BYTE_FIELDS:
                total += int(value)
        return total
