"""CATALOG.md: every check id of the acceptance documents -> set, tests, mode or gate step (AC-I4-06).

The `Tests` column is generated from the code (`python -m acceptance.setcatalog write`); everything else is
written by hand. The self-check (`python -m acceptance.setcatalog check`, part of `make acceptance-selftest`)
fails when
- an id of the documents has no row, or a row has an unknown id. The documents are every file of docs/ (the
  acceptance documents and the designs, also an id inside a range such as `AC-I3-04 .. 07`) and the check list
  of iteration 1, whose document is no longer in docs/ (`ITERATION_1_IDS`);
- a test names an id that does not exist, or the `Tests` column differs from the tests in the code;
- a test lives in a set that its row does not name;
- a row names a set but has no test and no marker; `not written yet` marks the checks of iteration 4 that a
  later task writes;
- a row carries the marker `not moved yet`: T-I4-05 moved every check of iterations 1 .. 3 and removed the
  iteration 3 suite, so the marker is never accepted any more.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

ID_PATTERN = re.compile(r"\b(AC|NC)-I(\d)-(\d{2})\b")
# "AC-I3-04 .. 07", "AC-I1-01..11", "NC-I3-01 .. NC-I3-03": every id of the range is meant.
RANGE_PATTERN = re.compile(r"\b(AC|NC)-I(\d)-(\d{2})\s*\.\.\s*(?:(?:AC|NC)-I\d-)?(\d{2})\b")
# docs/acceptance.md of package 1.0.0 (iteration 1): AC-I1-01 .. 12 and NC-I1-01 .. 05. The current
# acceptance.md names only some of them (AC-I2-17); the catalog keeps a row for each (T-I4-05 gate review).
ITERATION_1_IDS = frozenset(
    [f"AC-I1-{number:02d}" for number in range(1, 13)] + [f"NC-I1-{number:02d}" for number in range(1, 6)]
)
TEST_PATTERN = re.compile(r"^def (test_\w+)\(", re.MULTILINE)
TEST_ID_PATTERN = re.compile(r"(AC|NC)_I(\d)_(\d{2})")
ROW_PATTERN = re.compile(r"^\| ((?:AC|NC)-I\d-\d{2}) \|")
NOT_MOVED_MARKER = "not moved yet"
NOT_WRITTEN_MARKER = "not written yet"
NO_TESTS = "-"
TEST_SEPARATOR = "<br>"
SET_NAMES = (
    "market-data",
    "strategy-execution",
    "strategy-management",
    "strategy-outcomes",
    "gateway",
    "web",
    "system",
)
EVERY_SERVICE_SET = "each service set"
SELFTEST = "selftest"
GATE = "gate"
COMMON_DIR = "sets/common/"
SELFTEST_DIR = "selftest/"
GATE_DIR = "gate/"
COLUMNS = 5
TESTS_COLUMN = 2


@dataclass(frozen=True)
class CatalogRow:
    """One row: | ID | Set | Tests | Mode | Notes |."""

    check_id: str
    sets: str
    tests: tuple[str, ...]
    mode: str
    notes: str

    def named_sets(self) -> set[str]:
        """The set names the Set column mentions."""
        return {name for name in SET_NAMES if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", self.sets)}

    def has_marker(self) -> bool:
        """Whether the row is marked as a check of iteration 4 that a later task writes."""
        return NOT_WRITTEN_MARKER in f"{self.mode} {self.notes}"


class AcceptanceIds:
    """The check ids of the documents: every id they mention, also inside a range, and iteration 1."""

    @staticmethod
    def of(documents: Iterable[Path]) -> set[str]:
        """Every id mentioned in the documents, the ids inside their ranges and the iteration 1 ids."""
        found: set[str] = set(ITERATION_1_IDS)
        for document in documents:
            found |= AcceptanceIds.in_text(document.read_text(encoding="utf-8"))
        return found

    @staticmethod
    def in_text(text: str) -> set[str]:
        """The ids a text mentions, ranges expanded."""
        found = {match.group(0) for match in ID_PATTERN.finditer(text)}
        for match in RANGE_PATTERN.finditer(text):
            kind, iteration, first, last = match.groups()
            found.update(f"{kind}-I{iteration}-{number:02d}" for number in range(int(first), int(last) + 1))
        return found


class CheckTestScan:
    """Test functions of the sets and of the selftest whose names carry a check id."""

    def __init__(self, root: Path, directories: Sequence[str]) -> None:
        """Scan root/<directory>/**/test_*.py (text only, nothing is imported)."""
        self._by_id: dict[str, list[str]] = {}
        self._unknown_names: list[str] = []
        for directory in directories:
            for path in sorted((root / directory).rglob("test_*.py")):
                relative = path.relative_to(root).as_posix()
                for name in TEST_PATTERN.findall(path.read_text(encoding="utf-8")):
                    match = TEST_ID_PATTERN.search(name)
                    if match is None:
                        continue
                    check_id = f"{match.group(1)}-I{match.group(2)}-{match.group(3)}"
                    self._by_id.setdefault(check_id, []).append(f"{relative}::{name}")

    @property
    def by_id(self) -> Mapping[str, list[str]]:
        """id -> tests (`path::function`)."""
        return self._by_id


class CatalogFile:
    """The Markdown file: text around the table and the table rows."""

    def __init__(self, path: Path) -> None:
        """Parse path."""
        self._path = path
        self._lines = path.read_text(encoding="utf-8").splitlines()

    def rows(self) -> list[CatalogRow]:
        """The check rows in file order."""
        return [self._row(line) for line in self._lines if ROW_PATTERN.match(line)]

    def regenerated(self, scan: CheckTestScan) -> str:
        """The file with the Tests column taken from scan."""
        lines = []
        for line in self._lines:
            match = ROW_PATTERN.match(line)
            if match is None:
                lines.append(line)
                continue
            cells = self._cells(line)
            tests = scan.by_id.get(match.group(1), [])
            cells[TESTS_COLUMN] = TEST_SEPARATOR.join(f"`{test}`" for test in tests) if tests else NO_TESTS
            lines.append("| " + " | ".join(cells) + " |")
        return "\n".join(lines) + "\n"

    def text(self) -> str:
        """The file as it is."""
        return "\n".join(self._lines) + "\n"

    def _row(self, line: str) -> CatalogRow:
        cells = self._cells(line)
        tests = tuple(
            test.strip().strip("`")
            for test in cells[TESTS_COLUMN].split(TEST_SEPARATOR)
            if test.strip() != NO_TESTS
        )
        return CatalogRow(cells[0], cells[1], tests, cells[3], cells[4])

    def _cells(self, line: str) -> list[str]:
        cells = [cell.strip() for cell in line.strip().strip("|").split(" | ")]
        if len(cells) != COLUMNS:
            raise ValueError(f"{self._path.name}: a row needs {COLUMNS} columns: {line}")
        return cells


class CatalogCheck:
    """The self-check of AC-I4-06."""

    def __init__(self, known_ids: set[str], catalog: CatalogFile, scan: CheckTestScan) -> None:
        """Check catalog against the known ids and the scanned tests."""
        self._known = known_ids
        self._catalog = catalog
        self._scan = scan

    def problems(self) -> list[str]:
        """Every inconsistency; empty when the catalog is complete and current."""
        rows = self._catalog.rows()
        problems: list[str] = []
        listed = [row.check_id for row in rows]
        problems += [
            f"id {check_id} has no row in CATALOG.md" for check_id in sorted(self._known - set(listed))
        ]
        problems += [f"row of unknown id {check_id}" for check_id in sorted(set(listed) - self._known)]
        problems += [
            f"id {check_id} has more than one row"
            for check_id in sorted({i for i in listed if listed.count(i) > 1})
        ]
        problems += [
            f"test {test} names the unknown id {check_id}"
            for check_id, tests in sorted(self._scan.by_id.items())
            if check_id not in self._known
            for test in tests
        ]
        if self._catalog.text() != self._catalog.regenerated(self._scan):
            problems.append("the Tests column is not current: run `make acceptance-catalog`")
        for row in rows:
            problems += self._row_problems(row)
        return problems

    def _row_problems(self, row: CatalogRow) -> list[str]:
        problems = []
        for test in row.tests:
            if not self._test_in_named_set(row, test):
                problems.append(f"{row.check_id}: test {test} is not in a set its row names ({row.sets})")
        if NOT_MOVED_MARKER in f"{row.mode} {row.notes}":
            problems.append(f"{row.check_id}: marked '{NOT_MOVED_MARKER}' but the iteration 3 suite is gone")
        if row.named_sets() and not row.tests and not row.has_marker():
            problems.append(f"{row.check_id}: mapped to {row.sets} but no test carries the id")
        return problems

    @staticmethod
    def _test_in_named_set(row: CatalogRow, test: str) -> bool:
        if test.startswith(COMMON_DIR):
            return EVERY_SERVICE_SET in row.sets or "all" in row.sets.split()
        if test.startswith(SELFTEST_DIR):
            return SELFTEST in row.sets
        if test.startswith(GATE_DIR):
            return GATE in row.sets.split()
        return any(test.startswith(f"sets/{name}/") for name in row.named_sets())


class CatalogCli:
    """`check` prints the problems (exit 1 when there are any); `write` regenerates the Tests column."""

    TEST_DIRECTORIES = ("sets", "selftest", "gate")

    def __init__(self, suite_dir: Path, docs_dir: Path) -> None:
        """Use the suite at suite_dir (tests/acceptance) and the documents in docs_dir."""
        self._suite_dir = suite_dir
        self._docs_dir = docs_dir

    def check(self) -> CatalogCheck:
        """The self-check of the suite's CATALOG.md."""
        known = AcceptanceIds.of(sorted(self._docs_dir.glob("*.md")))
        scan = CheckTestScan(self._suite_dir, self.TEST_DIRECTORIES)
        catalog = CatalogFile(self._suite_dir / "CATALOG.md")
        return CatalogCheck(known, catalog, scan)

    def run(self, arguments: Sequence[str]) -> int:
        """Run the command."""
        command = arguments[0] if arguments else "check"
        if command == "write":
            catalog = CatalogFile(self._suite_dir / "CATALOG.md")
            scan = CheckTestScan(self._suite_dir, self.TEST_DIRECTORIES)
            (self._suite_dir / "CATALOG.md").write_text(catalog.regenerated(scan), encoding="utf-8")
            return 0
        problems = self.check().problems()
        for problem in problems:
            print(f"catalog: {problem}")
        print("catalog: complete" if not problems else f"catalog: {len(problems)} problem(s)")
        return 1 if problems else 0


if __name__ == "__main__":
    suite = Path(__file__).resolve().parents[1]
    raise SystemExit(
        CatalogCli(suite, Path(sys.argv[2]) if len(sys.argv) > 2 else suite.parents[1] / "docs").run(
            sys.argv[1:2]
        )
    )
