"""Which acceptance sets a change needs: the sets of the list of project elements (design-i5.md, TD-5)."""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from plan_elements.element_list import ElementList, ElementListLoader

NOTHING_SELECTED = "no acceptance set needed"
SHOWN_PATHS_PER_REASON = 3
DEFAULT_BASE = "origin/main"


@dataclass(frozen=True)
class PathDecision:
    """The sets one changed path needs and why."""

    path: str
    sets: tuple[str, ...]
    reason: str


@dataclass
class Selection:
    """The sets of a change with the reasons and paths behind them, in the order of the known sets."""

    known_sets: tuple[str, ...]
    decisions: list[PathDecision] = field(default_factory=list)

    def add(self, decision: PathDecision) -> None:
        """Record the decision for one path."""
        self.decisions.append(decision)

    def sets(self) -> tuple[str, ...]:
        """The selected sets in the order of the known sets."""
        chosen = {name for decision in self.decisions for name in decision.sets}
        return tuple(name for name in self.known_sets if name in chosen)

    def reasons_of(self, set_name: str) -> dict[str, list[str]]:
        """reason -> paths, for one selected set."""
        reasons: dict[str, list[str]] = {}
        for decision in self.decisions:
            if set_name in decision.sets:
                reasons.setdefault(decision.reason, []).append(decision.path)
        return reasons

    def unselected_paths(self) -> dict[str, list[str]]:
        """reason -> paths, for the paths that need no set."""
        reasons: dict[str, list[str]] = {}
        for decision in self.decisions:
            if not decision.sets:
                reasons.setdefault(decision.reason, []).append(decision.path)
        return reasons

    def render(self, base: str) -> list[str]:
        """The plan printed by `make acceptance-plan`: every selected set and why, or that none is needed."""
        lines = [f"acceptance selection against {base}: {len(self.decisions)} changed path(s)"]
        for set_name in self.sets():
            lines.append(f"  {set_name}")
            for reason, paths in self.reasons_of(set_name).items():
                lines.append(f"    - {reason}: {self._sample(paths)}")
        not_needed = self.unselected_paths()
        if not_needed:
            lines.append("  paths that need no set")
            for reason, paths in not_needed.items():
                lines.append(f"    - {reason}: {self._sample(paths)}")
        chosen = self.sets()
        lines.append(f"selected sets: {' '.join(chosen)}" if chosen else NOTHING_SELECTED)
        return lines

    @staticmethod
    def _sample(paths: Sequence[str]) -> str:
        shown = ", ".join(paths[:SHOWN_PATHS_PER_REASON])
        rest = len(paths) - SHOWN_PATHS_PER_REASON
        return f"{shown} and {rest} more" if rest > 0 else shown


class SelectionPolicy:
    """The sets of the list of project elements applied to a list of changed paths."""

    def __init__(self, element_list: ElementList) -> None:
        """Decide with the given list (the only source of path rules)."""
        self._list = element_list
        self._known: tuple[str, ...] = element_list.vocabulary.sets

    @property
    def known_sets(self) -> tuple[str, ...]:
        """Every service set, then the system set."""
        return self._known

    @classmethod
    def from_file(cls, path: Path) -> SelectionPolicy:
        """Read the list of project elements (elements.toml)."""
        return cls(ElementListLoader().load(path))

    def select(self, paths: Iterable[str]) -> Selection:
        """The selection for the changed paths (empty lines and duplicates are ignored)."""
        selection = Selection(self._known)
        for path in sorted({p.strip() for p in paths if p.strip()}):
            assignment = self._list.assign(path)
            selection.add(PathDecision(path, tuple(sorted(assignment.sets)), assignment.reason))
        return selection


class GitChanges:
    """Changed paths of a working copy: committed since the merge base, staged, unstaged, untracked."""

    def __init__(self, repository: Path) -> None:
        """Read the repository at repository."""
        self._repository = repository

    def paths(self, base: str) -> list[str]:
        """`git diff --name-only base...HEAD` plus the uncommitted and untracked files."""
        commands = (
            ["git", "diff", "--name-only", f"{base}...HEAD"],
            ["git", "diff", "--name-only", "HEAD"],
            ["git", "ls-files", "--others", "--exclude-standard"],
        )
        found: set[str] = set()
        for command in commands:
            result = subprocess.run(command, cwd=self._repository, capture_output=True, text=True, check=True)
            found.update(line for line in result.stdout.splitlines() if line.strip())
        return sorted(found)


class SelectionCli:
    """The command line of select.py: `plan` prints the sets and why, `sets` only their names."""

    def __init__(self, policy: SelectionPolicy, repository: Path) -> None:
        """Decide with policy; without --changed-from read the changes of the git repository at repository."""
        self._policy = policy
        self._repository = repository

    def run(self, arguments: Sequence[str]) -> int:
        """Parse the arguments, print the plan or the set names, return the exit code."""
        parser = argparse.ArgumentParser(prog="select.py", description="acceptance sets for a change")
        parser.add_argument("command", choices=("plan", "sets"))
        parser.add_argument("--base", default=DEFAULT_BASE)
        parser.add_argument("--changed-from", default=None, help="file with one path per line, - for stdin")
        options = parser.parse_args(arguments)
        selection = self._policy.select(self._changed_paths(options.changed_from, options.base))
        if options.command == "sets":
            print(" ".join(selection.sets()))
        else:
            print("\n".join(selection.render(options.base)))
        return 0

    def _changed_paths(self, source: str | None, base: str) -> list[str]:
        if source == "-":
            return sys.stdin.read().splitlines()
        if source is not None:
            return Path(source).read_text(encoding="utf-8").splitlines()
        return GitChanges(self._repository).paths(base)
