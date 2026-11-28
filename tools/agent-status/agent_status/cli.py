"""Command line application: options, wiring of the adapters, exit codes."""

from __future__ import annotations

import argparse
import os
import re
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import TextIO

from agent_status.analysis import DEFAULT_ERROR_PATTERN, StatusAnalyzer, Thresholds
from agent_status.host import ProcOutputProbe, SystemClock
from agent_status.model import AgentStatusError
from agent_status.plans import GitWorktrees, PlanParser, PlanStore
from agent_status.ports import AgentSource, Clock, OutputProbe, PlanSource
from agent_status.report import DurationFormatter, LineRenderer, TextRenderer
from agent_status.sessions import TranscriptStore
from agent_status.transcripts import TranscriptParser

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_ALERTS = 2
SECONDS_PER_MINUTE = 60
DEAD_GRACE_SECONDS = 120
CLAUDE_CONFIG_VARIABLE = "CLAUDE_CONFIG_DIR"
NOT_PATH_CHARACTER = re.compile(r"[^A-Za-z0-9]")


@dataclass(frozen=True)
class Options:
    """The parsed command line."""

    repository: Path
    transcripts: Path
    window: timedelta
    thresholds: Thresholds
    one_line: bool


class OptionParser:
    """Parses and checks the command line."""

    def parse(self, arguments: list[str]) -> Options:
        """Return the options; AgentStatusError when they are not usable."""
        parser = argparse.ArgumentParser(
            prog="agent-status",
            description="Read-only status of the Claude Code agents of this repository. "
            "Exit code: 0 no alerts, 2 alerts, 1 error.",
        )
        parser.add_argument("--repo", type=Path, default=Path.cwd(), help="repository root (default: cwd)")
        parser.add_argument("--transcripts", type=Path, help="transcript directory (default: from --repo)")
        parser.add_argument(
            "--window-hours", type=float, default=6.0, help="look at agents active within (6)"
        )
        parser.add_argument(
            "--quiet-minutes", type=float, default=10.0, help="STALLED after no output for (10)"
        )
        parser.add_argument("--no-response-minutes", type=float, default=15.0, help="NO-RESPONSE after (15)")
        parser.add_argument("--recent-minutes", type=float, default=30.0, help="show ended tasks for (30)")
        parser.add_argument("--error-pattern", default=DEFAULT_ERROR_PATTERN, help="regex of error lines")
        parser.add_argument("--line", action="store_true", help="print one summary line only")
        parsed = parser.parse_args(arguments)
        repository = Path(parsed.repo).resolve()
        transcripts = parsed.transcripts or self._default_transcripts(repository)
        if not transcripts.is_dir():
            raise AgentStatusError(f"no transcript directory {transcripts}; pass --transcripts")
        try:
            pattern = re.compile(parsed.error_pattern)
            thresholds = Thresholds(
                parsed.quiet_minutes * SECONDS_PER_MINUTE,
                parsed.no_response_minutes * SECONDS_PER_MINUTE,
                DEAD_GRACE_SECONDS,
                parsed.recent_minutes * SECONDS_PER_MINUTE,
                pattern,
            )
            window = timedelta(hours=parsed.window_hours)
        except (re.error, ValueError) as error:
            raise AgentStatusError(f"bad option: {error}") from error
        if window <= timedelta(0):
            raise AgentStatusError("--window-hours must be positive")
        return Options(repository, transcripts, window, thresholds, parsed.line)

    @staticmethod
    def _default_transcripts(repository: Path) -> Path:
        config = Path(os.environ.get(CLAUDE_CONFIG_VARIABLE) or Path.home() / ".claude")
        return config / "projects" / NOT_PATH_CHARACTER.sub("-", str(repository))


class Application:
    """Reads the agents and plans, analyses them and prints the report."""

    def __init__(self, clock: Clock, probe: OutputProbe, stdout: TextIO, stderr: TextIO) -> None:
        """Take the clock, the output probe and the streams."""
        self._clock = clock
        self._probe = probe
        self._stdout = stdout
        self._stderr = stderr

    @classmethod
    def for_host(cls, stdout: TextIO, stderr: TextIO) -> Application:
        """Return the application wired to the real clock and /proc."""
        return cls(SystemClock(), ProcOutputProbe(Path("/proc")), stdout, stderr)

    def run(self, arguments: list[str]) -> int:
        """Return the process exit code."""
        try:
            options = OptionParser().parse(arguments)
        except AgentStatusError as error:
            self._stderr.write(f"agent-status: {error}\n")
            return EXIT_ERROR
        agents: AgentSource = TranscriptStore(
            options.transcripts, TranscriptParser(), self._clock, options.window
        )
        roots = GitWorktrees(options.repository).roots()
        plans: PlanSource = PlanStore(roots, PlanParser(), self._clock, options.window)
        report = StatusAnalyzer(self._clock, self._probe, options.thresholds).analyze(
            agents.agents(), plans.plans()
        )
        if options.one_line:
            self._stdout.write(LineRenderer().render(report) + "\n")
        else:
            self._stdout.write(TextRenderer(DurationFormatter()).render(report))
        return EXIT_ALERTS if report.has_alerts else EXIT_OK
