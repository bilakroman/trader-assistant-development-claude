"""Command line application: subcommands, wiring of the adapters, the one result."""

from __future__ import annotations

import argparse
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import NoReturn, TextIO

from waitfor.container import ContainerInspector, ContainerWatch
from waitfor.github import (
    PULL_REQUEST_EVENT,
    SHORT_SHA,
    CiRunWatch,
    CommitResolver,
    CommitRun,
    GitHubApi,
    GivenRun,
    RepositoryResolver,
    RunSource,
)
from waitfor.host import (
    CgroupFiles,
    LocalFiles,
    ProcProcessTable,
    SignalGuard,
    SubprocessRunner,
    SystemClock,
)
from waitfor.model import (
    DEFAULT_CI_STUCK_MIN_S,
    DEFAULT_STUCK_MIN_S,
    PREFIX,
    Outcome,
    Result,
    Settings,
    SettingsReader,
    WaitError,
)
from waitfor.ports import CgroupSource, Clock, CommandRunner, FileSystem, ProcessTable
from waitfor.progress import StuckRule
from waitfor.sweep import Sweep
from waitfor.waiter import LogFollower, Waiter, WaitPolicy, Watch
from waitfor.watches import FileWatch, PidWatch, ProbeWatch

PROBE_TIMEOUT_S = 120.0
TOOL_SUBJECT = "wait-for"
ARGUMENT_SEPARATOR = "--"
COMMIT_PATTERN = re.compile(rf"^[0-9a-fA-F]{{{SHORT_SHA},40}}$")


class StrictArgumentParser(argparse.ArgumentParser):
    """An argument parser whose errors end the tool with the error result (exit 1), not argparse's exit 2."""

    def error(self, message: str) -> NoReturn:
        """Raise the error instead of exiting."""
        raise WaitError(f"bad arguments: {message}")


class OptionParser:
    """The subcommands and their options."""

    def parse(self, arguments: list[str]) -> argparse.Namespace:
        """Return the parsed command line."""
        parser = StrictArgumentParser(
            prog="wait-for", description="Wait for one event; end once with a result line (see README.md)."
        )
        parser.add_argument("--result-file", type=Path, help="also write the result lines to this file")
        commands = parser.add_subparsers(dest="command", required=True)
        pid = commands.add_parser("pid", help="a process ends")
        pid.add_argument("pid", type=int)
        self._log_option(pid)
        file = commands.add_parser("file", help="a file exists")
        file.add_argument("path", type=Path)
        self._log_option(file)
        ci_run = commands.add_parser("ci-run", help="a GitHub Actions run (or attempt) completes")
        run = ci_run.add_mutually_exclusive_group(required=True)
        run.add_argument("run_id", type=int, nargs="?")
        run.add_argument("--commit", help="the run of the commit with this SHA")
        run.add_argument("--pr", type=int, help="the run of the head commit of this pull request")
        ci_run.add_argument("--attempt", type=int)
        container = commands.add_parser("container", help="a container exits")
        container.add_argument("name")
        probe = commands.add_parser("probe", help="a command answers 0 (true); 10 is 'not yet'")
        probe.add_argument("--progress-from-output", action="store_true")
        self._log_option(probe)
        probe.add_argument("arguments", nargs=argparse.REMAINDER)
        sweep = commands.add_parser("sweep", help="processes whose working directory is under a directory")
        sweep.add_argument("directory", type=Path)
        sweep.add_argument("--kill", action="store_true")
        options = parser.parse_args(arguments)
        self._validate(options)
        return options

    @staticmethod
    def _log_option(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--log", type=Path, help="a log file whose growth is progress")

    @staticmethod
    def _validate(options: argparse.Namespace) -> None:
        if options.command == "probe" and options.arguments[:1] == [ARGUMENT_SEPARATOR]:
            options.arguments = options.arguments[1:]
        for name in ("pid", "run_id", "pr", "attempt"):
            value = getattr(options, name, None)
            if value is not None and value <= 0:
                raise WaitError(f"bad arguments: {name.replace('_', '-')} must be positive")
        if options.command == "ci-run":
            if options.attempt is not None and options.run_id is None:
                raise WaitError("bad arguments: --attempt needs a run id")
            if options.commit is not None and not COMMIT_PATTERN.match(options.commit):
                raise WaitError(f"bad arguments: --commit {options.commit!r} is not a commit SHA")


class Application:
    """Runs one subcommand and prints its one result."""

    def __init__(
        self,
        clock: Clock,
        table: ProcessTable,
        runner: CommandRunner,
        files: FileSystem,
        cgroups: CgroupSource,
        environment: Mapping[str, str],
        own_pid: int,
        stdout: TextIO,
    ) -> None:
        """Collaborators: the ports, the environment, the pid of this tool and the output stream."""
        self._clock = clock
        self._table = table
        self._runner = runner
        self._files = files
        self._cgroups = cgroups
        self._environment = environment
        self._own_pid = own_pid
        self._stdout = stdout

    @classmethod
    def for_host(cls, stdout: TextIO) -> Application:
        """Wire the application to the real host; SIGTERM and SIGINT end the wait with an error result."""
        SignalGuard().install()
        return cls(
            SystemClock(),
            ProcProcessTable(),
            SubprocessRunner(),
            LocalFiles(),
            CgroupFiles(),
            os.environ,
            os.getpid(),
            stdout,
        )

    def run(self, arguments: list[str]) -> int:
        """Run the command line `arguments`; print the result; return its exit code."""
        result_file: Path | None = None
        try:
            options = OptionParser().parse(arguments)
            result_file = options.result_file
            result = self._execute(options, SettingsReader(self._environment).read())
        except WaitError as error:
            result = Result(Outcome.ERROR, TOOL_SUBJECT, str(error))
        lines = result.lines()
        self._print(lines)
        if result_file is not None:
            return self._record(result_file, lines, result.code)
        return result.code

    def _execute(self, options: argparse.Namespace, settings: Settings) -> Result:
        if options.command == "sweep":
            return self._sweep(options)
        watch, default_minimum = self._watch(options)
        policy = WaitPolicy(
            settings.poll_s,
            StuckRule(settings.stuck_minimum(default_minimum), settings.stuck_factor),
            settings.max_s,
        )
        log_path: Path | None = getattr(options, "log", None)
        log = LogFollower(log_path, self._files) if log_path is not None else None
        waiter = Waiter(watch, policy, self._clock, log)
        self._print([waiter.start_line()])
        return waiter.wait()

    def _watch(self, options: argparse.Namespace) -> tuple[Watch, float]:
        command: str = options.command
        if command == "pid":
            return PidWatch(options.pid, self._table), DEFAULT_STUCK_MIN_S
        if command == "file":
            return FileWatch(options.path, self._files), DEFAULT_STUCK_MIN_S
        if command == "ci-run":
            return self._ci_run(options), DEFAULT_CI_STUCK_MIN_S
        if command == "container":
            inspector = ContainerInspector(self._runner, options.name)
            return ContainerWatch(options.name, inspector, self._cgroups, self._table), DEFAULT_STUCK_MIN_S
        probe = ProbeWatch(options.arguments, self._runner, PROBE_TIMEOUT_S, options.progress_from_output)
        return probe, DEFAULT_STUCK_MIN_S

    def _ci_run(self, options: argparse.Namespace) -> CiRunWatch:
        repository = RepositoryResolver(self._environment, self._runner).repository()
        api = GitHubApi(self._runner, repository)
        commits = CommitResolver(api)
        source: RunSource
        if options.commit is not None:
            sha = commits.of_commit(options.commit)
            source = CommitRun(api, sha, f"commit {sha[:SHORT_SHA]}", None)
        elif options.pr is not None:
            sha = commits.of_pull_request(options.pr)
            label = f"pr {options.pr} (commit {sha[:SHORT_SHA]})"
            source = CommitRun(api, sha, label, PULL_REQUEST_EVENT)
        else:
            source = GivenRun(options.run_id, options.attempt)
        return CiRunWatch(source, api, options.attempt)

    def _sweep(self, options: argparse.Namespace) -> Result:
        directory: Path = options.directory
        resolved = directory.resolve()
        if not resolved.is_dir():
            raise WaitError(f"sweep: {directory} is not a directory")
        sweep = Sweep(resolved, self._table, self._clock, self._own_pid)
        if options.kill:
            self._print([f"{PREFIX}ending the processes under {resolved}"])
            return sweep.kill()
        self._print([f"{PREFIX}listing the processes under {resolved}"])
        return sweep.report()

    def _print(self, lines: list[str]) -> None:
        for line in lines:
            self._stdout.write(line + "\n")
        self._stdout.flush()

    def _record(self, path: Path, lines: list[str], code: int) -> int:
        try:
            path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        except OSError as error:
            self._print([f"{PREFIX}cannot write the result file {path}: {error.strerror}"])
            return Outcome.ERROR.code
        return code
