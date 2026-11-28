"""Results of the checks of one set run, written for the runner: results.jsonl, checks.txt and failures.txt.

A check is a test function whose name carries an identifier of the acceptance documents (test_AC_I4_03_...). A
failure in setup or teardown (for example a contract violation that a stub received during the check) fails
the check.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import pytest

CHECK_NAME_PATTERN = re.compile(r"(AC|NC)_I(\d)_(\d{2})")
PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"
MAX_DETAIL_CHARS = 3000
RESULTS_FILE = "results.jsonl"
CHECKS_FILE = "checks.txt"
FAILURES_FILE = "failures.txt"


@dataclass
class SetCheckResult:
    """The outcome of one test of the set."""

    check_id: str
    test: str
    outcome: str
    seconds: float
    detail: str


class CheckIdentifier:
    """Identifiers in test names: test_AC_I4_03_set_isolation -> AC-I4-03."""

    @staticmethod
    def of(name: str) -> str | None:
        """The identifier a test name carries, or None."""
        match = CHECK_NAME_PATTERN.search(name)
        return None if match is None else f"{match.group(1)}-I{match.group(2)}-{match.group(3)}"


class SetResultWriter:
    """pytest plugin: collects one result per test and writes the files of the run directory at the end."""

    def __init__(self, run_dir: Path) -> None:
        """Write into run_dir."""
        self._run_dir = run_dir
        self._results: dict[str, SetCheckResult] = {}

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        """Record the call phase; a failed setup or teardown makes the test fail."""
        test = report.nodeid.split("/sets/", 1)[-1]
        check_id = CheckIdentifier.of(report.nodeid) or "-"
        known = self._results.get(report.nodeid)
        if report.when == "call" or (report.failed and known is None):
            outcome = PASS if report.passed else (SKIP if report.skipped else FAIL)
            detail = "" if report.passed else report.longreprtext[-MAX_DETAIL_CHARS:]
            self._results[report.nodeid] = SetCheckResult(check_id, test, outcome, report.duration, detail)
            return
        if known is not None and report.failed:
            known.outcome = FAIL
            known.detail = (
                f"{known.detail}\n[{report.when}] {report.longreprtext[-MAX_DETAIL_CHARS:]}".strip()
            )

    def pytest_sessionfinish(self, session: pytest.Session, exitstatus: int) -> None:
        """Append to results.jsonl, checks.txt (one line per check) and failures.txt.

        The runner starts every set run with an empty run directory; a set with several sessions (the system
        set) adds the results of each session to the same files.
        """
        self._run_dir.mkdir(parents=True, exist_ok=True)
        results = list(self._results.values())
        lines = [f"{r.outcome:<4}  {r.check_id:<9}  {r.test}  ({r.seconds:.1f} s)\n" for r in results]
        failures = [f"== {r.check_id} {r.test}\n{r.detail}\n\n" for r in results if r.outcome == FAIL]
        with (self._run_dir / RESULTS_FILE).open("a", encoding="utf-8") as handle:
            handle.writelines(json.dumps(asdict(result)) + "\n" for result in results)
        with (self._run_dir / CHECKS_FILE).open("a", encoding="utf-8") as handle:
            handle.writelines(lines)
        with (self._run_dir / FAILURES_FILE).open("a", encoding="utf-8") as handle:
            handle.writelines(failures)
