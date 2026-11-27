"""Which acceptance sets a change needs (docs/design-i4.md, "Acceptance suite: sets", "Selection")."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ALL_SETS_KEYWORD = "all"
NO_SETS_KEYWORD = "none"
UNMAPPED_REASON = "unmapped path"
NOTHING_SELECTED = "no acceptance set needed"
SET_PLACEHOLDER = "{set}"
SHOWN_PATHS_PER_REASON = 3
DEFAULT_BASE = "origin/main"


class SelectionConfigError(ValueError):
    """selection.yaml is not well formed."""


@dataclass(frozen=True)
class PathPattern:
    """A path pattern of selection.yaml: `**` any directories, `*` within one segment, `{set}` a set name."""

    text: str
    regex: re.Pattern[str]

    @classmethod
    def compile(cls, text: str) -> PathPattern:
        """Translate the pattern into an anchored regular expression."""
        parts: list[str] = []
        position = 0
        while position < len(text):
            if text.startswith("**/", position):
                parts.append("(?:.*/)?")
                position += 3
            elif text.startswith("**", position):
                parts.append(".*")
                position += 2
            elif text.startswith(SET_PLACEHOLDER, position):
                parts.append("(?P<set>[^/]+)")
                position += len(SET_PLACEHOLDER)
            elif text[position] == "*":
                parts.append("[^/]*")
                position += 1
            else:
                parts.append(re.escape(text[position]))
                position += 1
        return cls(text, re.compile("".join(parts) + r"\Z"))

    def captured_set(self, path: str) -> str | None:
        """The matched path's `{set}` segment ("" when the pattern has none); None when it does not match."""
        match = self.regex.match(path)
        if match is None:
            return None
        return match.groupdict().get("set") or ""


@dataclass(frozen=True)
class PathDecision:
    """The sets one changed path needs and why."""

    path: str
    sets: tuple[str, ...]
    reason: str


@dataclass(frozen=True)
class SelectionRule:
    """One rule: patterns, the sets they select and the reason printed for them."""

    patterns: tuple[PathPattern, ...]
    sets: tuple[str, ...]
    reason: str

    def decide(self, path: str, known_sets: Sequence[str]) -> PathDecision | None:
        """The decision for path when one of the patterns matches it (with a known set for `{set}`)."""
        for pattern in self.patterns:
            captured = pattern.captured_set(path)
            if captured is None or (captured and captured not in known_sets):
                continue
            chosen = tuple(name.replace(SET_PLACEHOLDER, captured) for name in self.sets)
            return PathDecision(path, chosen, self.reason.replace(SET_PLACEHOLDER, captured))
        return None


@dataclass
class Selection:
    """The sets of a change, each with the reasons and the paths behind them, in the order of the known sets."""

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
        """The plan as printed by `make acceptance-plan`: every selected set and why, or that none is needed."""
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
    """The rules of selection.yaml applied to a list of changed paths."""

    def __init__(self, service_sets: Sequence[str], system_set: str, rules: Sequence[SelectionRule]) -> None:
        """Use the given sets and rules (first matching rule wins)."""
        if not service_sets or not system_set:
            raise SelectionConfigError("selection.yaml needs service_sets and system_set")
        self._known = (*service_sets, system_set)
        self._rules = tuple(rules)

    @property
    def known_sets(self) -> tuple[str, ...]:
        """Every service set, then the system set."""
        return self._known

    @classmethod
    def from_file(cls, path: Path) -> SelectionPolicy:
        """Read selection.yaml."""
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(document, dict):
            raise SelectionConfigError(f"{path}: not a mapping")
        service_sets = tuple(str(name) for name in document.get("service_sets", ()))
        system_set = str(document.get("system_set", ""))
        known = (*service_sets, system_set)
        rules = [cls._rule(raw, known) for raw in document.get("rules", ())]
        return cls(service_sets, system_set, rules)

    def select(self, paths: Iterable[str]) -> Selection:
        """The selection for the changed paths (empty lines and duplicates are ignored)."""
        selection = Selection(self._known)
        for path in sorted({p.strip() for p in paths if p.strip()}):
            selection.add(self._decide(path))
        return selection

    def _decide(self, path: str) -> PathDecision:
        for rule in self._rules:
            decision = rule.decide(path, self._known)
            if decision is not None:
                return decision
        return PathDecision(path, self._known, UNMAPPED_REASON)

    @staticmethod
    def _rule(raw: object, known: Sequence[str]) -> SelectionRule:
        if not isinstance(raw, dict) or "paths" not in raw or "sets" not in raw or "reason" not in raw:
            raise SelectionConfigError(f"a rule needs paths, sets and reason: {raw}")
        sets_value = raw["sets"]
        if sets_value == ALL_SETS_KEYWORD:
            sets: tuple[str, ...] = tuple(known)
        elif sets_value == NO_SETS_KEYWORD:
            sets = ()
        else:
            sets = tuple(str(name) for name in sets_value)
            unknown = [name for name in sets if name != SET_PLACEHOLDER and name not in known]
            if unknown:
                raise SelectionConfigError(f"unknown sets {unknown} in rule {raw}")
        patterns = tuple(PathPattern.compile(str(text)) for text in raw["paths"])
        return SelectionRule(patterns, sets, str(raw["reason"]))


class GitChanges:
    """The changed paths of a working copy: committed since the merge base with base, staged, unstaged, untracked."""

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
            result = subprocess.run(
                command, cwd=self._repository, capture_output=True, text=True, check=True
            )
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
