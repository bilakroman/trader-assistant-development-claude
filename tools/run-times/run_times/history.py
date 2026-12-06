"""The history of runs kept outside git: read-only."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

JOURNAL_NAME = "journal.csv"
DURATIONS_NAME = "durations.txt"
LATEST = "latest"
SET_SEPARATOR = ":"


class RunNotFoundError(Exception):
    """A run reference names nothing."""


@dataclass(frozen=True)
class RunSource:
    """The files of one run."""

    run_id: str
    directory: Path
    journal_file: Path | None = None

    @property
    def journal(self) -> Path:
        """Path of the journal (a CSV file given by path is used as it is)."""
        return self.journal_file or self.directory / JOURNAL_NAME

    @property
    def durations(self) -> Path:
        """Path of the check durations (may not exist)."""
        return self.directory / DURATIONS_NAME


class RunHistory:
    """Lists and finds the runs of `<root>/<set>/<run-id>/`; it has no method that writes or deletes."""

    def __init__(self, root: Path) -> None:
        """Read the history under `root`; a missing root is an empty history."""
        self._root = root

    def runs(self) -> list[RunSource]:
        """Every run, oldest first (run ids start with the UTC time)."""
        if not self._root.is_dir():
            return []
        found = [
            RunSource(run.name, run)
            for set_dir in self._root.iterdir()
            if set_dir.is_dir()
            for run in set_dir.iterdir()
            if (run / JOURNAL_NAME).is_file()
        ]
        return sorted(found, key=lambda source: source.run_id)

    def find(self, reference: str) -> RunSource:
        """Find by a path, a run id, `latest` or `<set>:latest`."""
        path = Path(reference)
        if path.is_dir() and (path / JOURNAL_NAME).is_file():
            return RunSource(path.resolve().name, path)
        if path.is_file():
            if path.name == JOURNAL_NAME:
                return RunSource(path.resolve().parent.name, path.parent)
            return RunSource(path.resolve().stem, path.parent, path)
        runs = self.runs()
        if reference == LATEST or reference.endswith(SET_SEPARATOR + LATEST):
            wanted = reference.removesuffix(LATEST).removesuffix(SET_SEPARATOR)
            candidates = [r for r in runs if not wanted or r.directory.parent.name == wanted]
            if candidates:
                return candidates[-1]
        else:
            for source in runs:
                if source.run_id == reference:
                    return source
        raise RunNotFoundError(f"no run {reference!r} in {self._root}")
