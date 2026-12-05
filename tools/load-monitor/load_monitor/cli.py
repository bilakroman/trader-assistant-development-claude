"""Command line application: subcommands, wiring of the adapters, exit codes."""

from __future__ import annotations

import argparse
import os
from collections.abc import Mapping
from datetime import UTC
from pathlib import Path
from typing import TextIO

from load_monitor.attribution import AgentScope, HeavyReport
from load_monitor.collector import Collector, ProcParser, Sampler
from load_monitor.host import (
    DetachedSpawner,
    DockerContainerSource,
    DockerParser,
    EventStop,
    LiveProcessTable,
    LiveProcFiles,
    ProcessLineage,
    PsParser,
    PsProcessSource,
    SubprocessRunner,
    SystemClock,
)
from load_monitor.model import LoadMonitorError, Settings, SettingsReader
from load_monitor.monitor import Monitor
from load_monitor.ports import Clock, ProcessTable, Spawner
from load_monitor.storage import LOG_FILE_NAME, CsvReader, InstanceFile, LoadFiles

EXIT_OK = 0
EXIT_ERROR = 1
PREFIX = "load-monitor: "
STOP_WAIT_STEPS = 50
STOP_WAIT_STEP_S = 0.1


class OptionParser:
    """The subcommands."""

    def parse(self, arguments: list[str]) -> argparse.Namespace:
        """Return the parsed command line."""
        parser = argparse.ArgumentParser(prog="load-monitor", description="Host load collector and monitor.")
        commands = parser.add_subparsers(dest="command", required=True)
        commands.add_parser("start", help="start the collector detached; a second start does nothing")
        commands.add_parser("stop", help="stop the collector")
        commands.add_parser("status", help="show the collector, the newest file and a cleanup request")
        commands.add_parser("run", help="the collector itself, in the foreground (started by `start`)")
        commands.add_parser(
            "wait-critical",
            help="wait for a critical load; exit 0 critical, 1 error, 3 timeout, 4 collector stopped",
        )
        return parser.parse_args(arguments)


class Application:
    """Runs one subcommand."""

    def __init__(
        self,
        clock: Clock,
        stdout: TextIO,
        stderr: TextIO,
        environment: Mapping[str, str],
        tool_dir: Path,
        spawner: Spawner,
        table: ProcessTable,
    ) -> None:
        """Collaborators: clock, streams, environment, tool directory, spawner and process table."""
        self._clock = clock
        self._stdout = stdout
        self._stderr = stderr
        self._environment = environment
        self._tool_dir = tool_dir
        self._spawner = spawner
        self._table = table

    @classmethod
    def for_host(cls, stdout: TextIO, stderr: TextIO) -> Application:
        """Wire the application to the real host."""
        tool_dir = Path(__file__).resolve().parent.parent
        return cls(
            SystemClock(), stdout, stderr, os.environ, tool_dir, DetachedSpawner(tool_dir), LiveProcessTable()
        )

    def run(self, arguments: list[str]) -> int:
        """Run the command line `arguments`; return the exit code."""
        options = OptionParser().parse(arguments)
        try:
            settings = SettingsReader(self._environment, Path.home(), self._tool_dir.parent.parent).read()
            return self._dispatch(options.command, settings)
        except LoadMonitorError as error:
            self._stderr.write(f"{PREFIX}error: {error}\n")
            return EXIT_ERROR

    def _dispatch(self, command: str, settings: Settings) -> int:
        files = LoadFiles(settings.directory, settings.tag)
        instance = InstanceFile(settings.directory, self._table)
        if command == "start":
            return self._start(settings, files, instance)
        if command == "stop":
            return self._stop(instance)
        if command == "status":
            return self._status(files, instance)
        if command == "run":
            return self._collect(settings, files)
        return self._wait_critical(settings, files)

    def _start(self, settings: Settings, files: LoadFiles, instance: InstanceFile) -> int:
        settings.collector_interval_s()
        files.ensure_directory()
        pid = instance.running_pid()
        if pid is not None:
            self._stdout.write(f"{PREFIX}the collector already runs (pid {pid}); nothing started\n")
            return EXIT_OK
        request = files.request_cleanup(self._clock.now().astimezone(UTC).date())
        if request is not None:
            self._stdout.write(request)
        pid = self._spawner.spawn(settings.directory / LOG_FILE_NAME)
        instance.record(pid)
        day = self._clock.now().astimezone(UTC).date()
        self._stdout.write(f"{PREFIX}collector started (pid {pid}), file {files.path_for(day)}\n")
        return EXIT_OK

    def _stop(self, instance: InstanceFile) -> int:
        pid = instance.running_pid()
        if pid is None:
            instance.clear()
            self._stdout.write(f"{PREFIX}the collector does not run\n")
            return EXIT_OK
        self._table.terminate(pid)
        for _ in range(STOP_WAIT_STEPS):
            if not self._table.is_collector(pid):
                instance.clear()
                self._stdout.write(f"{PREFIX}collector stopped (pid {pid})\n")
                return EXIT_OK
            self._clock.sleep(STOP_WAIT_STEP_S)
        raise LoadMonitorError(f"the collector (pid {pid}) did not stop")

    def _status(self, files: LoadFiles, instance: InstanceFile) -> int:
        pid = instance.running_pid()
        self._stdout.write(f"{PREFIX}collector: {'running, pid ' + str(pid) if pid else 'not running'}\n")
        try:
            newest = files.newest()
            samples = CsvReader(newest).samples()
        except LoadMonitorError as error:
            self._stdout.write(f"{PREFIX}file: {error}\n")
        else:
            last = samples[-1].time.isoformat(timespec="seconds") if samples else "no rows yet"
            self._stdout.write(f"{PREFIX}file: {newest}, {len(samples)} rows, last row {last}\n")
        request = files.pending_request()
        if request is not None:
            self._stdout.write(f"{PREFIX}cleanup request (nothing is deleted without the owner):\n{request}")
        return EXIT_OK

    def _collect(self, settings: Settings, files: LoadFiles) -> int:
        stop = EventStop()
        stop.install()
        sampler = Sampler(LiveProcFiles(), self._clock, ProcParser())
        Collector(sampler, files, self._clock, stop, settings.collector_interval_s()).run()
        return EXIT_OK

    def _wait_critical(self, settings: Settings, files: LoadFiles) -> int:
        runner = SubprocessRunner()
        heavy = HeavyReport(
            PsProcessSource(runner, PsParser()),
            DockerContainerSource(runner, DockerParser()),
            AgentScope(settings.agent_roots, settings.compose_project),
            ProcessLineage(os.getpid()).pids(),
        )
        result = Monitor(settings, files, self._clock, heavy, self._stdout).wait()
        for line in result.message:
            self._stdout.write(line + "\n")
        return result.code
