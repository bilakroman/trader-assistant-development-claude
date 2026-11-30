"""Command line application: subcommands, wiring of the adapters, exit codes."""

from __future__ import annotations

import argparse
import os
from datetime import timedelta
from pathlib import Path
from typing import TextIO

from usage_limit.host import SnapshotCodec, SnapshotFile, SystemClock
from usage_limit.install import StatusLineInstaller
from usage_limit.model import UsageLimitError
from usage_limit.policy import UsageLevel, UsagePolicy
from usage_limit.ports import Clock
from usage_limit.statusline import SessionDataParser, StatusLine, StatusLineRenderer
from usage_limit.watch import ResumeWatcher, StopWaitResult, StopWatcher, UsageReader

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_HOLD_HEAVY = 3
EXIT_PAUSE = 4
EXIT_STOP_TIMEOUT = 3
LEVEL_EXIT_CODES = {
    UsageLevel.NORMAL: EXIT_OK,
    UsageLevel.HOLD_HEAVY: EXIT_HOLD_HEAVY,
    UsageLevel.PAUSE: EXIT_PAUSE,
}

CLAUDE_CONFIG_VARIABLE = "CLAUDE_CONFIG_DIR"
FILE_VARIABLE = "USAGE_LIMIT_FILE"
DEFAULT_FILE_NAME = "usage-limits.json"
DEFAULT_MAX_AGE_SECONDS = 180
DEFAULT_STOP_INTERVAL_SECONDS = 30
DEFAULT_STOP_TIMEOUT_SECONDS = 6 * 3600
DEFAULT_RESUME_MARGIN_SECONDS = 300
DEFAULT_RESUME_MAX_WAIT_SECONDS = 5 * 3600 + 30 * 60
DEFAULT_REFRESH_SECONDS = 60
PREFIX = "usage-limit: "


class OptionParser:
    """The subcommands and their options."""

    def parse(self, arguments: list[str]) -> argparse.Namespace:
        """Return the parsed command line."""
        parser = argparse.ArgumentParser(
            prog="usage-limit", description="Five-hour usage limit of the account."
        )
        parser.add_argument("--file", type=Path, default=self._default_file(), help="shared usage file")
        commands = parser.add_subparsers(dest="command", required=True)
        commands.add_parser(
            "statusline", help="status line command: reads stdin, stores the limits, prints a line"
        )
        check = commands.add_parser(
            "check", help="print the level; exit 0 normal, 3 hold heavy work, 4 pause"
        )
        self._add_reader_options(check)
        stop = commands.add_parser(
            "wait-stop", help="wait until the pause threshold; exit 0 pause, 3 timeout"
        )
        self._add_reader_options(stop)
        stop.add_argument("--interval", type=int, default=DEFAULT_STOP_INTERVAL_SECONDS, help="seconds")
        stop.add_argument("--timeout", type=int, default=DEFAULT_STOP_TIMEOUT_SECONDS, help="seconds")
        resume = commands.add_parser(
            "wait-resume", help="wait until the five-hour reset plus the margin; exit 0"
        )
        resume.add_argument("--margin", type=int, default=DEFAULT_RESUME_MARGIN_SECONDS, help="seconds")
        resume.add_argument("--max-wait", type=int, default=DEFAULT_RESUME_MAX_WAIT_SECONDS, help="seconds")
        install = commands.add_parser("install", help="install the status line for the current user")
        install.add_argument("--refresh", type=int, default=DEFAULT_REFRESH_SECONDS, help="seconds")
        return parser.parse_args(arguments)

    @staticmethod
    def _add_reader_options(command: argparse.ArgumentParser) -> None:
        command.add_argument("--max-age", type=int, default=DEFAULT_MAX_AGE_SECONDS, help="seconds")
        command.add_argument("--hold-heavy", type=float, default=UsagePolicy().hold_heavy, help="percent")
        command.add_argument("--pause", type=float, default=UsagePolicy().pause, help="percent")

    @staticmethod
    def _default_file() -> Path:
        configured = os.environ.get(FILE_VARIABLE)
        return Path(configured) if configured else ClaudeDirectory.path() / DEFAULT_FILE_NAME


class StreamWaitLog:
    """Writes the reports of a wait to a text stream as soon as they happen."""

    def __init__(self, stream: TextIO) -> None:
        """Write to `stream`."""
        self._stream = stream

    def write(self, message: str) -> None:
        """Write one prefixed line and flush it."""
        self._stream.write(f"{PREFIX}{message}\n")
        self._stream.flush()


class ClaudeDirectory:
    """The Claude Code configuration directory of the user."""

    @staticmethod
    def path() -> Path:
        """Return CLAUDE_CONFIG_DIR, or ~/.claude."""
        configured = os.environ.get(CLAUDE_CONFIG_VARIABLE)
        return Path(configured) if configured else Path.home() / ".claude"


class Application:
    """Runs one subcommand."""

    def __init__(self, clock: Clock, stdin: TextIO, stdout: TextIO, stderr: TextIO, tool_dir: Path) -> None:
        """Collaborators: the clock, the standard streams and the directory of this tool."""
        self._clock = clock
        self._stdin = stdin
        self._stdout = stdout
        self._stderr = stderr
        self._tool_dir = tool_dir

    @classmethod
    def for_host(cls, stdin: TextIO, stdout: TextIO, stderr: TextIO) -> Application:
        """Wire the application to the real host."""
        return cls(SystemClock(), stdin, stdout, stderr, Path(__file__).resolve().parent.parent)

    def run(self, arguments: list[str]) -> int:
        """Run the command line `arguments`; return the exit code."""
        options = OptionParser().parse(arguments)
        store = SnapshotFile(options.file, SnapshotCodec())
        if options.command == "statusline":
            return self._status_line(store)
        try:
            return self._dispatch(options, store)
        except UsageLimitError as error:
            self._stderr.write(f"{PREFIX}error: {error}\n")
            return EXIT_ERROR

    def _dispatch(self, options: argparse.Namespace, store: SnapshotFile) -> int:
        if options.command == "check":
            return self._check(self._reader(options, store))
        if options.command == "wait-stop":
            return self._wait_stop(options, self._reader(options, store))
        if options.command == "wait-resume":
            return self._wait_resume(options, store)
        return self._install(options)

    def _status_line(self, store: SnapshotFile) -> int:
        # The status line must always show something: an error is shown in the line instead of failing.
        line = StatusLine(SessionDataParser(), store, StatusLineRenderer(None), self._clock)
        try:
            self._stdout.write(line.run(self._stdin.read()) + "\n")
        except (UsageLimitError, OSError) as error:
            self._stdout.write(f"usage: error ({error})\n")
        return EXIT_OK

    def _reader(self, options: argparse.Namespace, store: SnapshotFile) -> UsageReader:
        policy = UsagePolicy(options.hold_heavy, options.pause)
        return UsageReader(store, policy, self._clock, timedelta(seconds=options.max_age))

    def _check(self, reader: UsageReader) -> int:
        reading = reader.current()
        self._stdout.write(PREFIX + reading.describe(None) + "\n")
        return LEVEL_EXIT_CODES[reading.level]

    def _wait_stop(self, options: argparse.Namespace, reader: UsageReader) -> int:
        interval = timedelta(seconds=options.interval)
        timeout = timedelta(seconds=options.timeout)
        self._stdout.write(
            f"{PREFIX}waiting for {options.pause:.0f}% of the five-hour limit, every {interval}\n"
        )
        self._stdout.flush()
        watcher = StopWatcher(reader, self._clock, interval, timeout, StreamWaitLog(self._stdout))
        result, reading = watcher.wait()
        if reading is not None:
            self._stdout.write(PREFIX + reading.describe(None) + "\n")
        if result is StopWaitResult.PAUSE:
            self._stdout.write(
                f"{PREFIX}PAUSE: pause threshold reached; record the state and run wait-resume\n"
            )
            return EXIT_OK
        self._stdout.write(f"{PREFIX}TIMEOUT: threshold not reached in {timeout}; start wait-stop again\n")
        return EXIT_STOP_TIMEOUT

    def _wait_resume(self, options: argparse.Namespace, store: SnapshotFile) -> int:
        margin = timedelta(seconds=options.margin)
        watcher = ResumeWatcher(store, self._clock, margin, timedelta(seconds=options.max_wait))
        until = watcher.resume_time()
        self._stdout.write(f"{PREFIX}waiting until {until.astimezone().strftime('%Y-%m-%d %H:%M %Z')}\n")
        self._stdout.flush()
        watcher.wait(until)
        self._stdout.write(f"{PREFIX}RESUME: the five-hour window has reset; resume work and run wait-stop\n")
        return EXIT_OK

    def _install(self, options: argparse.Namespace) -> int:
        installer = StatusLineInstaller(self._tool_dir, ClaudeDirectory.path(), options.refresh)
        command = installer.install()
        self._stdout.write(f"{PREFIX}status line installed: {command} (refresh {options.refresh} s)\n")
        self._stdout.write(f"{PREFIX}it starts in new Claude Code sessions and after /statusline reloads\n")
        return EXIT_OK
