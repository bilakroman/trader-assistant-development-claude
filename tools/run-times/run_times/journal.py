"""The journal of one run: rows, block spans and the violations found while reading."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

JOURNAL_HEADER = ("time", "run", "set", "block", "event", "result")
EVENT_BEGIN = "begin"
EVENT_END = "end"
EVENT_CHECK = "check"
EVENT_SNAPSHOT = "snapshot"
KNOWN_EVENTS = (EVENT_BEGIN, EVENT_END, EVENT_CHECK, EVENT_SNAPSHOT)
RESULT_UNCLOSED = "unclosed"


class JournalError(Exception):
    """The journal cannot be read at all (not a violation of its rules)."""


@dataclass(frozen=True)
class JournalRow:
    """One row of the journal."""

    time: datetime
    run: str
    set_name: str
    block: str
    event: str
    result: str


@dataclass(frozen=True)
class BlockSpan:
    """One block from its begin to its end; `depth` is the number of blocks open around it."""

    name: str
    begin: datetime
    end: datetime
    depth: int
    result: str

    @property
    def seconds(self) -> float:
        """Wall time of the span."""
        return (self.end - self.begin).total_seconds()

    def contains(self, moment: datetime) -> bool:
        """Tell whether `moment` lies in the span, borders included."""
        return self.begin <= moment <= self.end


class Journal:
    """Rows of a journal with the block pairs and the violations of its rules."""

    def __init__(self, rows: list[JournalRow]) -> None:
        """Pair the begin and end rows; violations are collected in `problems`, not raised."""
        if not rows:
            raise JournalError("the journal has no rows")
        self._rows = rows
        self._problems: list[str] = []
        self._spans = self._pair(rows)

    @classmethod
    def from_text(cls, text: str) -> Journal:
        """Parse CSV text; an unreadable row or header is an error."""
        reader = csv.reader(io.StringIO(text))
        header = next(reader, None)
        if header is None or tuple(header) != JOURNAL_HEADER:
            raise JournalError(f"the journal header must be {','.join(JOURNAL_HEADER)}")
        rows = [cls._row(number, fields) for number, fields in enumerate(reader, start=2) if fields]
        return cls(rows)

    @classmethod
    def from_path(cls, path: Path) -> Journal:
        """Read the journal file at `path`."""
        try:
            return cls.from_text(path.read_text(encoding="utf-8"))
        except OSError as error:
            raise JournalError(f"cannot read {path}: {error}") from error

    @staticmethod
    def _row(number: int, fields: list[str]) -> JournalRow:
        if len(fields) != len(JOURNAL_HEADER):
            raise JournalError(f"line {number}: {len(fields)} fields instead of {len(JOURNAL_HEADER)}")
        try:
            moment = datetime.fromisoformat(fields[0])
        except ValueError as error:
            raise JournalError(f"line {number}: bad time {fields[0]!r}") from error
        if moment.tzinfo is None:
            raise JournalError(f"line {number}: the time {fields[0]!r} has no timezone")
        if fields[4] not in KNOWN_EVENTS:
            raise JournalError(f"line {number}: unknown event {fields[4]!r}")
        return JournalRow(moment, fields[1], fields[2], fields[3], fields[4], fields[5])

    def _pair(self, rows: list[JournalRow]) -> list[BlockSpan]:
        spans: list[BlockSpan] = []
        open_blocks: list[tuple[str, datetime]] = []
        previous = rows[0]
        for index, row in enumerate(rows, start=2):
            if row.time < previous.time:
                self._problems.append(f"line {index}: time {row.time.isoformat()} is before the previous row")
            previous = row
            if row.event == EVENT_BEGIN:
                open_blocks.append((row.block, row.time))
            elif row.event == EVENT_END:
                self._close(spans, open_blocks, row, index)
        last = max(row.time for row in rows)
        for depth, (name, begin) in reversed(list(enumerate(open_blocks))):
            self._problems.append(f"block {name} begins at {begin.isoformat()} and has no end")
            spans.append(BlockSpan(name, begin, last, depth, RESULT_UNCLOSED))
        return spans

    def _close(
        self, spans: list[BlockSpan], open_blocks: list[tuple[str, datetime]], row: JournalRow, index: int
    ) -> None:
        position = next(
            (i for i in range(len(open_blocks) - 1, -1, -1) if open_blocks[i][0] == row.block), None
        )
        if position is None:
            self._problems.append(f"line {index}: end of block {row.block} that was not begun")
            return
        if position != len(open_blocks) - 1:
            self._problems.append(f"line {index}: block {row.block} ends while {open_blocks[-1][0]} is open")
        name, begin = open_blocks.pop(position)
        spans.append(BlockSpan(name, begin, max(row.time, begin), position, row.result))

    @property
    def problems(self) -> list[str]:
        """The violations found: unclosed or unmatched blocks, times going back."""
        return list(self._problems)

    @property
    def spans(self) -> list[BlockSpan]:
        """The block spans, ordered by begin time and depth."""
        return sorted(self._spans, key=lambda span: (span.begin, span.depth))

    @property
    def begin(self) -> datetime:
        """Time of the earliest row."""
        return min(row.time for row in self._rows)

    @property
    def end(self) -> datetime:
        """Time of the latest row."""
        return max(row.time for row in self._rows)

    @property
    def run_id(self) -> str:
        """The run id written in the rows."""
        return self._rows[0].run

    def checks(self) -> list[JournalRow]:
        """Return the check rows."""
        return [row for row in self._rows if row.event == EVENT_CHECK]

    def snapshots(self) -> list[JournalRow]:
        """Return the snapshot rows of the host."""
        return [row for row in self._rows if row.event == EVENT_SNAPSHOT]
