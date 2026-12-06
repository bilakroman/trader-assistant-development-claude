"""The kinds of checks (docs/design-i6.md, item 9; AC-I6-14, NC-I6-05).

Every test function of `sets/`, `selftest/` and `gate/` carries exactly one marker
`@pytest.mark.kind("<kind>")` (registered once, in pyproject.toml). The markers are read from the source text
(`ast`): no test is imported.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

KINDS = ("behaviour", "prod", "dev", "tool", "manual", "inactive")
MARKER = "kind"
MARK_NAMESPACE = "mark"
PYTEST_MODULE = "pytest"
TEST_PREFIX = "test_"
TEST_FILES = "test_*.py"
# A marker that is not `kind("<literal>")` (a variable, no argument, a keyword): it names no kind.
UNREADABLE = ""


class KindList:
    """The six kinds, in the order the catalog lists them."""

    @staticmethod
    def contains(kind: str) -> bool:
        """Whether kind is one of the kinds."""
        return kind in KINDS

    @staticmethod
    def described() -> str:
        """The kinds as a text for messages."""
        return ", ".join(KINDS)


class KindMarkerReader:
    """The kind markers of the top-level test functions of one source text."""

    def read(self, source: str) -> dict[str, tuple[str, ...]]:
        """Test function name -> the kinds its `kind` markers name (empty: no marker)."""
        found: dict[str, tuple[str, ...]] = {}
        for node in ast.parse(source).body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith(TEST_PREFIX):
                found[node.name] = tuple(
                    self._kind(decorator) for decorator in node.decorator_list if self._is_marker(decorator)
                )
        return found

    @staticmethod
    def _is_marker(decorator: ast.expr) -> bool:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        return (
            isinstance(target, ast.Attribute)
            and target.attr == MARKER
            and isinstance(target.value, ast.Attribute)
            and target.value.attr == MARK_NAMESPACE
            and isinstance(target.value.value, ast.Name)
            and target.value.value.id == PYTEST_MODULE
        )

    @staticmethod
    def _kind(decorator: ast.expr) -> str:
        if not isinstance(decorator, ast.Call) or decorator.keywords or len(decorator.args) != 1:
            return UNREADABLE
        argument = decorator.args[0]
        if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
            return argument.value
        return UNREADABLE


@dataclass(frozen=True)
class MarkedTest:
    """The kind of one test (`path::function`); None when its markers do not name exactly one known kind."""

    test: str
    markers: tuple[str, ...]

    @property
    def kind(self) -> str | None:
        """The test's kind when it is valid."""
        if len(self.markers) == 1 and KindList.contains(self.markers[0]):
            return self.markers[0]
        return None

    def problem(self) -> str | None:
        """Why the test has no valid kind; None when it has one."""
        if not self.markers:
            return f"test {self.test} has no kind marker (@pytest.mark.{MARKER}(...))"
        if len(self.markers) > 1:
            return f"test {self.test} has more than one kind marker"
        if self.markers[0] == UNREADABLE:
            return f'test {self.test}: the kind marker needs one string literal: {MARKER}("<kind>")'
        if not KindList.contains(self.markers[0]):
            return f"test {self.test} has the kind '{self.markers[0]}', not one of {KindList.described()}"
        return None


class KindScan:
    """The kinds of every test function of root/<directory>/**/test_*.py."""

    def __init__(self, root: Path, directories: Sequence[str], reader: KindMarkerReader) -> None:
        """Read the markers of every test file under the directories (text only)."""
        self._by_test: dict[str, MarkedTest] = {}
        for directory in directories:
            for path in sorted((root / directory).rglob(TEST_FILES)):
                relative = path.relative_to(root).as_posix()
                for name, markers in reader.read(path.read_text(encoding="utf-8")).items():
                    test = f"{relative}::{name}"
                    self._by_test[test] = MarkedTest(test, markers)

    @property
    def by_test(self) -> Mapping[str, MarkedTest]:
        """`path::function` -> its kind."""
        return self._by_test

    def kind_of(self, test: str) -> str | None:
        """The valid kind of a test, None when it has none or is unknown."""
        found = self._by_test.get(test)
        return found.kind if found is not None else None

    def problems(self) -> list[str]:
        """Every test without exactly one known kind."""
        return [problem for kind in self._by_test.values() if (problem := kind.problem()) is not None]

    def counts(self) -> dict[str, int]:
        """Kind -> number of tests, every kind listed."""
        counts = dict.fromkeys(KINDS, 0)
        for test in self._by_test.values():
            if test.kind is not None:
                counts[test.kind] += 1
        return counts
