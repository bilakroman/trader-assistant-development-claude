"""Files of the tool: the CSV logs, the cleanup request and the pid file."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from load_monitor.model import CSV_HEADER, LoadMonitorError, LoadSample
from load_monitor.ports import ProcessTable

FILE_PATTERN = re.compile(r"load-(\d{4}-\d{2}-\d{2})-([A-Za-z0-9_.-]+)\.csv")
CLEANUP_REQUEST_NAME = "cleanup-request.txt"
PID_FILE_NAME = "collector.pid"
LOG_FILE_NAME = "collector.log"
OLD_FILE_DAYS = 31


class CsvLog:
    """One CSV file that rows are appended to."""

    def __init__(self, path: Path) -> None:
        """Append to `path`; the header is written when the file is new or empty."""
        self._path = path

    def append(self, sample: LoadSample) -> None:
        """Append one row and flush it."""
        is_new = not self._path.exists() or self._path.stat().st_size == 0
        with self._path.open("a", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            if is_new:
                writer.writerow(CSV_HEADER)
            writer.writerow(sample.to_row())
            stream.flush()


class CsvReader:
    """Reads the samples of one CSV file."""

    def __init__(self, path: Path) -> None:
        """Read `path`."""
        self._path = path

    def samples(self) -> list[LoadSample]:
        """Return all samples; a damaged last row (a write in progress) is ignored."""
        try:
            with self._path.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.reader(stream))
        except OSError as error:
            raise LoadMonitorError(f"cannot read {self._path}: {error}") from error
        if not rows or tuple(rows[0]) != CSV_HEADER:
            raise LoadMonitorError(f"{self._path} does not start with the header {','.join(CSV_HEADER)}")
        body = rows[1:]
        samples: list[LoadSample] = []
        for index, row in enumerate(body):
            try:
                samples.append(LoadSample.from_row(row))
            except LoadMonitorError:
                if index != len(body) - 1:
                    raise
        return samples


@dataclass(frozen=True)
class OldFile:
    """A log file older than one month."""

    name: str
    age_days: int


class LoadFiles:
    """The directory of the CSV logs."""

    def __init__(self, directory: Path, tag: str) -> None:
        """Manage the logs of iteration `tag` in `directory`."""
        self._directory = directory
        self._tag = tag

    def ensure_directory(self) -> None:
        """Create the directory when it is missing."""
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise LoadMonitorError(f"cannot create the directory {self._directory}: {error}") from error

    def path_for(self, day: date) -> Path:
        """Return the file of this tag for `day`."""
        return self._directory / f"load-{day.isoformat()}-{self._tag}.csv"

    def newest(self) -> Path:
        """Return the most recently written CSV file; raise when there is none."""
        if not self._directory.is_dir():
            raise LoadMonitorError(f"the directory {self._directory} does not exist")
        candidates = [path for path in self._directory.iterdir() if FILE_PATTERN.fullmatch(path.name)]
        if not candidates:
            raise LoadMonitorError(f"no load-<date>-<tag>.csv file in {self._directory}; start the collector")
        return max(candidates, key=lambda path: (path.stat().st_mtime, path.name))

    def old_files(self, today: date) -> list[OldFile]:
        """Return the log files whose date is older than one month, oldest first."""
        if not self._directory.is_dir():
            return []
        found: list[OldFile] = []
        for path in sorted(self._directory.iterdir()):
            match = FILE_PATTERN.fullmatch(path.name)
            if match is None:
                continue
            age = (today - date.fromisoformat(match.group(1))).days
            if age > OLD_FILE_DAYS:
                found.append(OldFile(path.name, age))
        return found

    def request_cleanup(self, today: date) -> str | None:
        """Write the cleanup request for old files and return its text; return None when none is old.

        Nothing is deleted: the owner decides.
        """
        old = self.old_files(today)
        if not old:
            return None
        lines = [f"Files older than one month in {self._directory} (the owner decides; nothing is deleted):"]
        lines += [f"{item.name}  {item.age_days} days" for item in old]
        text = "\n".join(lines) + "\n"
        (self._directory / CLEANUP_REQUEST_NAME).write_text(text, encoding="utf-8")
        return text

    def pending_request(self) -> str | None:
        """Return the text of the cleanup request, or None."""
        path = self._directory / CLEANUP_REQUEST_NAME
        return path.read_text(encoding="utf-8") if path.is_file() else None


class InstanceFile:
    """The pid file that keeps the collector to one instance."""

    def __init__(self, directory: Path, table: ProcessTable) -> None:
        """Keep the pid file in `directory`; `table` tells whether a pid is a live collector."""
        self._path = directory / PID_FILE_NAME
        self._table = table

    def running_pid(self) -> int | None:
        """Return the pid of the running collector, or None (a stale file counts as none)."""
        try:
            pid = int(self._path.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return None
        return pid if self._table.is_collector(pid) else None

    def record(self, pid: int) -> None:
        """Store `pid` as the running collector."""
        self._path.write_text(f"{pid}\n", encoding="utf-8")

    def clear(self) -> None:
        """Remove the pid file."""
        self._path.unlink(missing_ok=True)
