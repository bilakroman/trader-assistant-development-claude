"""Collection and presentation of check results."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from acceptance.catalog import (
    DERIVED_CHECK,
    DERIVED_FROM,
    FAST,
    REGRESSION,
    STRATEGY_REGRESSION_CHECK,
    CheckCatalog,
    CheckDefinition,
)
from acceptance.jsontypes import JsonObject

PASS = "PASS"
FAIL = "FAIL"
NOT_RUN = "NOT RUN"
MAX_DETAIL_LINES = 12
GENERATOR_REGRESSION_CHECK = "AC-I3-15"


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
                result = CheckResult(
                    entry["check_id"], entry["outcome"], float(entry["seconds"]), entry["detail"]
                )
                known = latest.get(result.check_id)
                latest[result.check_id] = result if known is None else self._merge(known, result)
        return latest

    @staticmethod
    def _merge(known: CheckResult, new: CheckResult) -> CheckResult:
        """A check made of several test functions or runs passes only when every one of them passed."""
        worst = known if known.outcome != PASS else new
        return CheckResult(new.check_id, worst.outcome, known.seconds + new.seconds, worst.detail)


class ResultTable:
    """Renders the table of all checks: ID, result, duration."""

    def __init__(self, results: dict[str, CheckResult], run_set: str = REGRESSION) -> None:
        """Render the results of the fast or the regression set; checks without a result are NOT RUN."""
        self._results = dict(results)
        self._set = run_set
        if run_set == REGRESSION:
            self._results[DERIVED_CHECK] = self.derived()
            self._results[GENERATOR_REGRESSION_CHECK] = self.regression_summary()

    def all_passed(self) -> bool:
        """True when every automated check ran and passed."""
        return all(self._outcome(check_id) == PASS for check_id in self._required())

    def _required(self) -> tuple[str, ...]:
        if self._set == FAST:
            return CheckCatalog.identifiers_of(FAST)
        return (*CheckCatalog.identifiers_of(REGRESSION), STRATEGY_REGRESSION_CHECK)

    def regression_summary(self) -> CheckResult:
        """AC-I3-15: every iteration 1 and 2 check passed in generator mode."""
        earlier = [i for i in CheckCatalog.identifiers_of(REGRESSION) if i != GENERATOR_REGRESSION_CHECK]
        failing = [i for i in earlier if self._results.get(i) is None or self._results[i].outcome != PASS]
        seconds = sum(r.seconds for i, r in self._results.items() if i in earlier)
        return CheckResult(
            GENERATOR_REGRESSION_CHECK,
            FAIL if failing else PASS,
            seconds,
            "not passed: " + ", ".join(failing),
        )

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
        for definition in self._shown():
            result = self._results.get(definition.check_id)
            seconds = result.seconds if result else 0.0
            total += seconds
            outcome = self._outcome(definition.check_id)
            lines.append(f"| {definition.check_id} | {outcome} | {seconds:.1f} s | {definition.title} |")
        lines.append(
            f"| total | {PASS if self.all_passed() else FAIL} | {total:.1f} s | "
            f"set {self._set}; manual checks are not run |"
        )
        for definition in self._shown():
            result = self._results.get(definition.check_id)
            if result is not None and result.outcome != PASS:
                shown = result.detail.splitlines()[:MAX_DETAIL_LINES]
                lines.extend(
                    ["", f"{definition.check_id} {result.outcome}:", *(f"    {line}" for line in shown)]
                )
        return "\n".join(lines)

    def _shown(self) -> tuple[CheckDefinition, ...]:
        if self._set == FAST:
            return tuple(d for d in CheckCatalog.DEFINITIONS if d.tier == FAST)
        return tuple(
            d
            for d in CheckCatalog.DEFINITIONS
            if d.tier == REGRESSION or d.check_id == STRATEGY_REGRESSION_CHECK
        )

    def _outcome(self, check_id: str) -> str:
        result = self._results.get(check_id)
        return NOT_RUN if result is None else result.outcome
