"""Command line application: `report` and `clean` on the recorded API answers."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, TextIO

from ci_cache.answers import RecordedAnswers
from ci_cache.model import CiCacheError, CleanupPolicy
from ci_cache.reports import CleanupListing, GithubReport, SizeFormat, TextReport

EXIT_OK = 0
EXIT_FAILURE = 1
FORMAT_TEXT = "text"
FORMAT_GITHUB = "github"


class Clock(Protocol):
    """The source of the current time."""

    def now(self) -> datetime:
        """Return the current time with time zone."""
        ...


class SystemClock:
    """The real clock, in UTC."""

    def now(self) -> datetime:
        """Return the current UTC time."""
        return datetime.now(UTC)


class Application:
    """Parses the command line and runs the report or the cleanup selection."""

    def __init__(self, stdout: TextIO, stderr: TextIO, clock: Clock) -> None:
        """Take the output streams and the clock."""
        self._stdout = stdout
        self._stderr = stderr
        self._clock = clock
        self._sizes = SizeFormat()

    def run(self, argv: list[str]) -> int:
        """Return the process exit code."""
        arguments = self._parser().parse_args(argv)
        answers = RecordedAnswers(Path(arguments.answers))
        try:
            if arguments.command == "report":
                self._report(answers, arguments.format)
            else:
                policy = CleanupPolicy(
                    arguments.max_age_days, answers.closed_pull_requests(), arguments.scope
                )
                self._clean(answers, policy, Path(arguments.selected_file))
        except (CiCacheError, OSError) as error:
            self._stderr.write(f"ci-cache: {error}\n")
            return EXIT_FAILURE
        return EXIT_OK

    def _report(self, answers: RecordedAnswers, output_format: str) -> None:
        renderer = GithubReport(self._sizes) if output_format == FORMAT_GITHUB else TextReport(self._sizes)
        self._stdout.write(renderer.render(answers.usage(), answers.inventory()))

    def _clean(self, answers: RecordedAnswers, policy: CleanupPolicy, selected_file: Path) -> None:
        usage = answers.usage()
        candidates = policy.select(answers.inventory(), self._clock.now())
        listing = CleanupListing(self._sizes)
        selected_file.write_text(listing.selection(candidates), encoding="utf-8")
        self._stdout.write(f"GitHub Actions cache: {self._sizes.usage(usage)}\n")
        self._stdout.write(listing.render(candidates))

    def _parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog="ci_cache", description="GitHub Actions cache report and cleanup."
        )
        commands = parser.add_subparsers(dest="command", required=True)
        report = commands.add_parser("report", help="print the cache usage and the largest entries")
        report.add_argument("--answers", required=True, help="directory of the recorded API answers")
        report.add_argument("--format", choices=[FORMAT_TEXT, FORMAT_GITHUB], default=FORMAT_TEXT)
        clean = commands.add_parser("clean", help="list the entries to delete and write the selection file")
        clean.add_argument("--answers", required=True, help="directory of the recorded API answers")
        clean.add_argument(
            "--max-age-days", type=int, required=True, help="entries unused this long are listed"
        )
        clean.add_argument("--scope", default=None, help="list every index entry of this scope instead")
        clean.add_argument("--selected-file", required=True, help="where to write `<id><TAB><key>` lines")
        return parser
