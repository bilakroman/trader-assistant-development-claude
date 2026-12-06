"""Command line: `run-times <run> [--compare <run> ...] [--load]` and `run-times list`."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import TextIO

from run_times.comparison import RunComparison
from run_times.history import RunHistory, RunNotFoundError
from run_times.journal import Journal, JournalError
from run_times.load import CollectorCsv, LoadJoin
from run_times.report import DurationsFile, RunReport

LIST_COMMAND = "list"
HISTORY_ENV = "RUN_HISTORY_DIR"
COLLECTOR_ENV = "LOAD_MONITOR_DIR"
DEFAULT_HISTORY = Path.home() / ".claude" / "run-history"
DEFAULT_COLLECTOR = Path.home() / ".claude" / "dev-monitoring"
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2


class Application:
    """Parses the arguments and prints the reports."""

    def __init__(self, history: RunHistory, collector: CollectorCsv, out: TextIO, err: TextIO) -> None:
        """Wire the history, the collector files and the output streams."""
        self._history = history
        self._collector = collector
        self._out = out
        self._err = err

    @classmethod
    def for_host(cls, out: TextIO, err: TextIO) -> Application:
        """Build the application with the directories of the environment."""
        history = Path(os.environ.get(HISTORY_ENV) or DEFAULT_HISTORY)
        collector = Path(os.environ.get(COLLECTOR_ENV) or DEFAULT_COLLECTOR)
        return cls(RunHistory(history), CollectorCsv(collector), out, err)

    def run(self, argv: list[str]) -> int:
        """Run one command; returns the exit code."""
        parser = argparse.ArgumentParser(prog="run-times", description="Time of runs by named blocks.")
        parser.add_argument(
            "run", help="run id, path of a run directory or journal, latest, <set>:latest, or list"
        )
        parser.add_argument("--compare", nargs="+", default=[], metavar="RUN", help="runs to compare with")
        parser.add_argument("--load", action="store_true", help="add the host load and memory per block")
        try:
            args = parser.parse_args(argv)
        except SystemExit as stop:
            return EXIT_USAGE if stop.code else EXIT_OK
        try:
            if args.run == LIST_COMMAND:
                return self._list()
            return self._show(args.run, args.compare, args.load)
        except (RunNotFoundError, JournalError) as error:
            self._err.write(f"run-times: {error}\n")
            return EXIT_ERROR

    def _list(self) -> int:
        for source in self._history.runs():
            self._out.write(f"{source.run_id}  {source.directory}\n")
        return EXIT_OK

    def _show(self, reference: str, others: list[str], with_load: bool) -> int:
        sources = [self._history.find(ref) for ref in [reference, *others]]
        loaded = [(source, Journal.from_path(source.journal)) for source in sources]
        reports = [
            RunReport(source.run_id, journal, DurationsFile.from_path(source.durations))
            for source, journal in loaded
        ]
        if len(reports) > 1:
            self._out.write(RunComparison(reports).render() + "\n")
        if len(reports) == 1 or with_load:
            for (_, journal), report in zip(loaded, reports, strict=True):
                self._out.write(("\n" if len(reports) > 1 else "") + self._report(journal, report, with_load))
        return EXIT_OK

    def _report(self, journal: Journal, report: RunReport, with_load: bool) -> str:
        load = None
        if with_load:
            rows = self._collector.rows(journal.begin, journal.end)
            load = LoadJoin(journal, rows)
        return report.render(load) + "\n"
