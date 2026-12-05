"""Adapters to the host: clock, /proc, ps, docker, signals and the detached process."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from load_monitor.model import LoadMonitorError
from load_monitor.ports import CommandRunner, ContainerInfo, ProcessInfo

COMMAND_TIMEOUT_S = 30
PS_ARGUMENTS = ["ps", "-eo", "pid=,pcpu=,args=", "--sort=-pcpu"]
DOCKER_PS_ARGUMENTS = [
    "docker",
    "ps",
    "--format",
    '{{.Names}}\t{{.Label "com.docker.compose.project"}}'
    '\t{{.Label "com.docker.compose.project.working_dir"}}',
]
DOCKER_STATS_ARGUMENTS = ["docker", "stats", "--no-stream", "--format", "{{.Name}}\t{{.CPUPerc}}"]
COLLECTOR_COMMAND = "load_monitor"
COLLECTOR_SUBCOMMAND = "run"


class SystemClock:
    """The real clock."""

    def now(self) -> datetime:
        """Return the current UTC time."""
        return datetime.now(UTC)

    def sleep(self, seconds: float) -> None:
        """Wait for `seconds`."""
        time.sleep(seconds)


class EventStop:
    """A stop request set by SIGTERM or SIGINT; its wait ends at once when it is set."""

    def __init__(self) -> None:
        """Start with no stop requested."""
        self._event = threading.Event()

    def install(self) -> None:
        """Make SIGTERM and SIGINT request the stop."""
        for number in (signal.SIGTERM, signal.SIGINT):
            signal.signal(number, self._handle)

    def wait(self, seconds: float) -> bool:
        """Wait up to `seconds`; return True when a stop was requested."""
        return self._event.wait(seconds)

    def _handle(self, number: int, frame: object) -> None:
        self._event.set()


class LiveProcFiles:
    """/proc/loadavg and /proc/meminfo of this machine."""

    def loadavg(self) -> str:
        """Return the text of /proc/loadavg."""
        return self._read("/proc/loadavg")

    def meminfo(self) -> str:
        """Return the text of /proc/meminfo."""
        return self._read("/proc/meminfo")

    @staticmethod
    def _read(name: str) -> str:
        try:
            return Path(name).read_text(encoding="ascii")
        except OSError as error:
            raise LoadMonitorError(f"cannot read {name}: {error}") from error


class SubprocessRunner:
    """Runs commands with a timeout."""

    def run(self, arguments: list[str]) -> str:
        """Return the standard output of the command."""
        try:
            done = subprocess.run(  # noqa: S603 - fixed argument lists, no shell
                arguments, capture_output=True, text=True, timeout=COMMAND_TIMEOUT_S, check=False
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise LoadMonitorError(f"{arguments[0]} failed: {error}") from error
        if done.returncode != 0:
            raise LoadMonitorError(f"{arguments[0]} exited with {done.returncode}")
        return done.stdout


class PsParser:
    """Parses the output of `ps -eo pid=,pcpu=,args=`."""

    def parse(self, text: str) -> list[tuple[int, float, str]]:
        """Return (pid, cpu percent, command) of each line."""
        rows: list[tuple[int, float, str]] = []
        for line in text.splitlines():
            parts = line.split(None, 2)
            if len(parts) < 3:
                continue
            try:
                rows.append((int(parts[0]), float(parts[1]), parts[2]))
            except ValueError as error:
                raise LoadMonitorError(f"cannot parse a ps line: {line!r}") from error
        return rows


class PsProcessSource:
    """Processes from `ps`, with their working directories from /proc/<pid>/cwd.

    The CPU figure of `ps` is the share of the process lifetime, not of the last minute.
    """

    def __init__(self, runner: CommandRunner, parser: PsParser) -> None:
        """Run `ps` through `runner`."""
        self._runner = runner
        self._parser = parser

    def processes(self) -> list[ProcessInfo]:
        """Return the processes, heaviest first."""
        rows = self._parser.parse(self._runner.run(PS_ARGUMENTS))
        return [ProcessInfo(pid, cpu, command, self._cwd(pid)) for pid, cpu, command in rows]

    @staticmethod
    def _cwd(pid: int) -> Path | None:
        try:
            return Path(os.readlink(f"/proc/{pid}/cwd"))
        except OSError:
            return None


class ProcessLineage:
    """The pids of a process and of its ancestors (the shell, make and timeout that started it)."""

    def __init__(self, pid: int) -> None:
        """Start from `pid`."""
        self._pid = pid

    def pids(self) -> frozenset[int]:
        """Return `pid` and all its ancestors that /proc shows."""
        found: set[int] = set()
        current = self._pid
        while current > 1 and current not in found:
            found.add(current)
            current = self._parent(current)
        return frozenset(found)

    def _parent(self, pid: int) -> int:
        try:
            stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii", errors="replace")
        except OSError:
            return 0
        # The command name may hold spaces and parentheses; the fields start after the last ")".
        fields = stat.rpartition(")")[2].split()
        return int(fields[1]) if len(fields) > 1 and fields[1].isdecimal() else 0


class DockerParser:
    """Parses the tab-separated output of `docker ps` and `docker stats`."""

    def parse(self, listing: str, statistics: str) -> list[ContainerInfo]:
        """Join the two outputs by container name."""
        cpu_by_name = {}
        for line in statistics.splitlines():
            name, _, cpu = line.partition("\t")
            cpu_by_name[name] = self._percent(cpu)
        containers: list[ContainerInfo] = []
        for line in listing.splitlines():
            fields = (line.split("\t") + ["", ""])[:3]
            name, project, directory = fields
            if name not in cpu_by_name:
                continue
            containers.append(
                ContainerInfo(name, cpu_by_name[name], project, Path(directory) if directory else None)
            )
        return containers

    @staticmethod
    def _percent(text: str) -> float:
        try:
            return float(text.strip().rstrip("%"))
        except ValueError:
            return 0.0


class DockerContainerSource:
    """Containers from `docker ps` and `docker stats --no-stream`."""

    def __init__(self, runner: CommandRunner, parser: DockerParser) -> None:
        """Run docker through `runner`."""
        self._runner = runner
        self._parser = parser

    def containers(self) -> list[ContainerInfo]:
        """Return the running containers."""
        listing = self._runner.run(DOCKER_PS_ARGUMENTS)
        statistics = self._runner.run(DOCKER_STATS_ARGUMENTS)
        return self._parser.parse(listing, statistics)


class LiveProcessTable:
    """Questions about process ids of this machine."""

    def is_collector(self, pid: int) -> bool:
        """Return True when `pid` runs `python -m load_monitor run`."""
        try:
            raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        except OSError:
            return False
        words = raw.decode(errors="replace").split("\0")
        return COLLECTOR_COMMAND in words and COLLECTOR_SUBCOMMAND in words

    def terminate(self, pid: int) -> None:
        """Send SIGTERM to `pid`."""
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError as error:
            raise LoadMonitorError(f"cannot stop process {pid}: {error}") from error


class DetachedSpawner:
    """Starts the collector in its own session so that it outlives the terminal; no system service."""

    def __init__(self, tool_dir: Path) -> None:
        """`tool_dir` holds the load_monitor package."""
        self._tool_dir = tool_dir

    def spawn(self, log_path: Path) -> int:
        """Start `python -m load_monitor run`, appending its output to `log_path`; return its pid."""
        environment = dict(os.environ, PYTHONPATH=str(self._tool_dir), PYTHONDONTWRITEBYTECODE="1")
        with log_path.open("ab") as log:
            process = subprocess.Popen(  # noqa: S603 - fixed argument list, no shell
                [sys.executable, "-m", COLLECTOR_COMMAND, COLLECTOR_SUBCOMMAND],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                env=environment,
                start_new_session=True,
            )
        return process.pid
