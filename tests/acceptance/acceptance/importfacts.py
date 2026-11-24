"""Facts about the import command and the stored imported candles, as the orchestrator collected them."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from acceptance.hostfacts import HostFacts

COUNT_WORDS = ("rows", "read", "inserted", "updated", "unchanged")
SECOND_PREFIX_LENGTH = 19


@dataclass(frozen=True)
class ImportLine:
    """The result line of one file in the output of the import command."""

    text: str
    counts: dict[str, int]

    @classmethod
    def find(cls, output: str, file_name: str, instrument: str) -> ImportLine:
        """The line that names the file (or, failing that, the instrument) and carries counts."""
        lines = [
            line for line in output.splitlines() if file_name in line or re.search(rf"\b{instrument}\b", line)
        ]
        assert lines, f"the output has no line for {instrument}:\n{output}"
        text = lines[-1] if len(lines) == 1 else max(lines, key=lambda line: len(cls._counts(line)))
        return cls(text, cls._counts(text))

    @staticmethod
    def _counts(text: str) -> dict[str, int]:
        counts: dict[str, int] = {}
        for word in COUNT_WORDS:
            after = re.search(rf"\b{word}\b\W{{0,3}}(\d+)", text)
            before = re.search(rf"(\d+)\s+{word}\b", text)
            found = after or before
            if found:
                counts[word] = int(found.group(1))
        return counts

    @property
    def rows_read(self) -> int | None:
        """Rows read from the file."""
        return self.counts.get("rows", self.counts.get("read"))

    @property
    def says_unchanged(self) -> bool:
        """Whether the line reports the file as unchanged (a status word or only unchanged rows)."""
        if self.counts.get("inserted", 0) or self.counts.get("updated", 0):
            return False
        return "unchanged" in self.text.lower()


@dataclass(frozen=True)
class FileRecord:
    """One row of import_files."""

    name: str
    size_bytes: int
    sha256: str
    rows: int
    first_time: str
    last_time: str


@dataclass(frozen=True)
class DatabaseDump:
    """imported_candles totals and import_files rows, dumped by the orchestrator."""

    rows: dict[str, int]
    checksums: dict[str, str]
    files: dict[str, FileRecord]

    @classmethod
    def read(cls, facts: HostFacts, name: str) -> DatabaseDump:
        """Parse the `kind|...` lines of the dump."""
        rows: dict[str, int] = {}
        checksums: dict[str, str] = {}
        files: dict[str, FileRecord] = {}
        for line in facts.text(name).splitlines():
            parts = line.split("|")
            if parts[0] == "rows":
                rows[parts[1]] = int(parts[2])
            elif parts[0] == "checksum":
                checksums[parts[1]] = parts[2]
            elif parts[0] == "file":
                files[parts[1]] = FileRecord(
                    parts[1],
                    int(parts[2]),
                    parts[3],
                    int(parts[4]),
                    parts[5][:SECOND_PREFIX_LENGTH],
                    parts[6][:SECOND_PREFIX_LENGTH],
                )
        return cls(rows, checksums, files)


class FixtureFile:
    """The facts about one fixture file that the import must reproduce."""

    def __init__(self, path: Path) -> None:
        """Read the file."""
        self._path = path
        lines = path.read_text(encoding="utf-8").splitlines()
        self.data_lines = lines[1:]

    @property
    def rows(self) -> int:
        """The number of data rows."""
        return len(self.data_lines)

    @property
    def size_bytes(self) -> int:
        """The size of the file."""
        return self._path.stat().st_size

    @property
    def sha256(self) -> str:
        """The digest of the file."""
        return hashlib.sha256(self._path.read_bytes()).hexdigest()

    @property
    def first_time(self) -> str:
        """The time of the first row, as in the file."""
        return self.data_lines[0].split(",")[0]

    @property
    def last_time(self) -> str:
        """The time of the last row, as in the file."""
        return self.data_lines[-1].split(",")[0]
