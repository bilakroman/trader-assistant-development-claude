"""Plan files (`plans/*.md`, AGENTS.md "Plan file"): ticked steps and the first open step."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from agent_status.model import PlanProgress
from agent_status.ports import Clock

STEP = re.compile(r"^\s*- \[([ xX])\] (.*)$")
ALL_DONE = "all steps ticked"
STEP_WIDTH = 90
WORKTREE_PREFIX = "worktree "


class PlanParser:
    """Reads the step list of one plan."""

    def parse(self, name: str, text: str, updated_at: datetime) -> PlanProgress | None:
        """Return the progress, or None when the file has no step list."""
        done = 0
        total = 0
        current = ""
        for line in text.splitlines():
            step = STEP.match(line)
            if step is None:
                continue
            total += 1
            if step.group(1) != " ":
                done += 1
            elif not current:
                current = self._shorten(step.group(2))
        if total == 0:
            return None
        return PlanProgress(name, done, total, current or ALL_DONE, updated_at)

    @staticmethod
    def _shorten(text: str) -> str:
        flat = " ".join(text.split())
        return flat if len(flat) <= STEP_WIDTH else flat[: STEP_WIDTH - 1] + "…"


class GitWorktrees:
    """The working copies of the repository: the main one and the task worktrees."""

    def __init__(self, repository: Path) -> None:
        """Take any directory inside the repository."""
        self._repository = repository

    def roots(self) -> list[Path]:
        """Return every worktree root; only the repository itself when git cannot answer."""
        try:
            listing = subprocess.run(
                ["git", "-C", str(self._repository), "worktree", "list", "--porcelain"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        except (OSError, subprocess.CalledProcessError):
            return [self._repository]
        roots = [
            Path(line.removeprefix(WORKTREE_PREFIX))
            for line in listing.splitlines()
            if line.startswith(WORKTREE_PREFIX)
        ]
        return roots or [self._repository]


class PlanStore:
    """Plans changed within the window, in all worktrees; the newest copy of each plan name wins."""

    def __init__(self, roots: Iterable[Path], parser: PlanParser, clock: Clock, window: timedelta) -> None:
        """Take the worktree roots, the parser, the clock and the window."""
        self._roots = list(roots)
        self._parser = parser
        self._clock = clock
        self._window = window

    def plans(self) -> list[PlanProgress]:
        """Return the recent plans, most recently changed last."""
        since = self._clock.now() - self._window
        newest: dict[str, PlanProgress] = {}
        for root in self._roots:
            for path in (root / "plans").glob("*.md"):
                updated = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
                if updated < since:
                    continue
                progress = self._parser.parse(
                    path.stem, path.read_text(encoding="utf-8", errors="replace"), updated
                )
                known = newest.get(path.stem)
                if progress is not None and (known is None or known.updated_at < updated):
                    newest[path.stem] = progress
        return sorted(newest.values(), key=lambda plan: plan.updated_at)
