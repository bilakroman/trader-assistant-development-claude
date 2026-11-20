"""Collection and presentation of check results."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from acceptance.catalog import DERIVED_CHECK, DERIVED_FROM, CheckCatalog
from acceptance.jsontypes import JsonObject

PASS = "PASS"
FAIL = "FAIL"
NOT_RUN = "NOT RUN"
MAX_DETAIL_LINES = 12


@dataclass(frozen=True)
class CheckResult:
    """The outcome of one check."""

    check_id: str
    outcome: str
    seconds: float
    detail: str


class ResultStore:
    """Appends results during the run; every pytest invocation of a run adds to the same file."""

    def __init__(self, path: Path) -> None:
        """Use path as the results file."""
        self._path = path

    def add(self, result: CheckResult) -> None:
        """Append one result."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "check_id": result.check_id,
            "outcome": result.outcome,
            "seconds": result.seconds,
            "detail": result.detail,
        }
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")

    def latest(self) -> dict[str, CheckResult]:
        """The last result of every check that ran."""
        latest: dict[str, CheckResult] = {}
        if self._path.exists():
            for line in self._path.read_text(encoding="utf-8").splitlines():
                entry: JsonObject = json.loads(line)
                latest[entry["check_id"]] = CheckResult(
                    entry["check_id"], entry["outcome"], float(entry["seconds"]), entry["detail"]
                )
        return latest


class ResultTable:
    """Renders the table of all checks: ID, result, duration."""

    def __init__(self, results: dict[str, CheckResult]) -> None:
        """Render the given results; checks without a result are shown as NOT RUN."""
        self._results = dict(results)
        self._results[DERIVED_CHECK] = self.derived()

    def all_passed(self) -> bool:
        """True when every automated check ran and passed."""
        return all(self._outcome(check_id) == PASS for check_id in CheckCatalog.identifiers())

    def derived(self) -> CheckResult:
        """AC-I2-17 passes when the five iteration 1 checks it names pass."""
        parts = [self._results.get(check_id) for check_id in DERIVED_FROM]
        seconds = sum(part.seconds for part in parts if part)
        failing = [
            check_id
            for check_id, part in zip(DERIVED_FROM, parts, strict=True)
            if part is None or part.outcome != PASS
        ]
        return CheckResult(
            DERIVED_CHECK, FAIL if failing else PASS, seconds, "not passed: " + ", ".join(failing)
        )

    def render(self) -> str:
        """The table, followed by the details of failed checks."""
        lines = ["| ID | Result | Duration | Check |", "| --- | --- | --- | --- |"]
        total = 0.0
        for definition in CheckCatalog.DEFINITIONS:
            result = self._results.get(definition.check_id)
            seconds = result.seconds if result else 0.0
            total += seconds
            outcome = self._outcome(definition.check_id)
            lines.append(f"| {definition.check_id} | {outcome} | {seconds:.1f} s | {definition.title} |")
        lines.append(
            f"| total | {PASS if self.all_passed() else FAIL} | {total:.1f} s | AC-I2-16, 18: not run |"
        )
        for definition in CheckCatalog.DEFINITIONS:
            result = self._results.get(definition.check_id)
            if result is not None and result.outcome != PASS:
                shown = result.detail.splitlines()[:MAX_DETAIL_LINES]
                lines.extend(
                    ["", f"{definition.check_id} {result.outcome}:", *(f"    {line}" for line in shown)]
                )
        return "\n".join(lines)

    def _outcome(self, check_id: str) -> str:
        result = self._results.get(check_id)
        return NOT_RUN if result is None else result.outcome
