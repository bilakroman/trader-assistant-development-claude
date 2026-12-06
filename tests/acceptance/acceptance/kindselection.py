"""The kinds a run selects (docs/design-i6.md, item 12; AC-I6-15).

The dev run of one service (`run-set.sh --dev <service>`) runs only the tests of the kinds `behaviour` and
`dev`: it names them in ACCEPTANCE_KINDS, and the hook of sets/conftest.py keeps the tests of those kinds and
deselects the others. Without ACCEPTANCE_KINDS every test runs, as in every set run before.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from acceptance.kinds import KindList

KINDS_VARIABLE = "ACCEPTANCE_KINDS"
SEPARATOR = ","
NO_KIND = "none"
RAN = "ran"
NOT_RUN = "not-run"


class UnknownKindError(ValueError):
    """A kind of ACCEPTANCE_KINDS that is not one of the six."""


@dataclass(frozen=True)
class KindedTest:
    """One collected test (`path::function`) and its kind (None: it has no valid kind marker)."""

    test: str
    kind: str | None

    @classmethod
    def from_marker(cls, test: str, arguments: tuple[object, ...] | None) -> KindedTest:
        """The test with the kind its marker's arguments name (None: no marker, or not one string)."""
        if arguments is None or len(arguments) != 1 or not isinstance(arguments[0], str):
            return cls(test, None)
        return cls(test, arguments[0])


@dataclass(frozen=True)
class KindPartition:
    """The tests a selection keeps and those it leaves out."""

    selected: tuple[KindedTest, ...]
    left_out: tuple[KindedTest, ...]

    def listing(self) -> list[str]:
        """One line per test: `ran|not-run <kind> <test>`, in the order of collection within each group."""
        return [
            *(f"{RAN} {test.kind or NO_KIND} {test.test}" for test in self.selected),
            *(f"{NOT_RUN} {test.kind or NO_KIND} {test.test}" for test in self.left_out),
        ]


class KindSelection:
    """Keeps the tests whose kind is one of the selected kinds; a test without a kind is never kept."""

    def __init__(self, kinds: Sequence[str]) -> None:
        """Fail fast on an empty list or a kind that is not one of the six."""
        if not kinds:
            raise UnknownKindError(f"{KINDS_VARIABLE} names no kind; kinds: {KindList.described()}")
        unknown = [kind for kind in kinds if not KindList.contains(kind)]
        if unknown:
            raise UnknownKindError(
                f"{KINDS_VARIABLE}: unknown kind {', '.join(unknown)}; kinds: {KindList.described()}"
            )
        self._kinds = frozenset(kinds)

    @classmethod
    def from_environment(cls, environment: Mapping[str, str]) -> KindSelection | None:
        """The selection ACCEPTANCE_KINDS names (comma separated); None when it is unset or empty."""
        value = environment.get(KINDS_VARIABLE, "").strip()
        if not value:
            return None
        return cls([kind.strip() for kind in value.split(SEPARATOR) if kind.strip()])

    def selects(self, kind: str | None) -> bool:
        """Whether a test of this kind runs."""
        return kind is not None and kind in self._kinds

    def partition(self, tests: Sequence[KindedTest]) -> KindPartition:
        """The tests split into kept and left out, each in the given order."""
        return KindPartition(
            selected=tuple(test for test in tests if self.selects(test.kind)),
            left_out=tuple(test for test in tests if not self.selects(test.kind)),
        )
