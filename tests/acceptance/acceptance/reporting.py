"""Command line entry point that prints the result table of a run."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from acceptance.catalog import FAST, REGRESSION
from acceptance.config import Settings
from acceptance.results import ResultStore, ResultTable

RESULTS_FILE = "results.jsonl"
TABLE_FILE = "results.md"


class ReportCommand:
    """Prints the table of the run and reports through the exit code whether every check passed."""

    def __init__(self, run_dir: Path) -> None:
        """Read results from run_dir."""
        self._run_dir = run_dir

    def run(self) -> int:
        """Print the table, save it next to the results, return 0 only if all checks passed."""
        run_set = FAST if os.environ.get("ACCEPTANCE_SET", FAST) == "fast" else REGRESSION
        table = ResultTable(ResultStore(self._run_dir / RESULTS_FILE).latest(), run_set)
        text = table.render()
        (self._run_dir / TABLE_FILE).write_text(text + "\n", encoding="utf-8")
        sys.stdout.write(text + "\n")
        return 0 if table.all_passed() else 1


if __name__ == "__main__":
    sys.exit(ReportCommand(Settings.from_environment().run_dir).run())
