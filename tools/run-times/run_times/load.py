"""The host load per block: the collector's CSV joined with the journal by UTC time."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from run_times.journal import BlockSpan, Journal, JournalRow

COLLECTOR_INTERVAL = timedelta(seconds=15)
KIB_PER_MIB = 1024
NOT_AVAILABLE = "n/a"
NEAREST_MARK = "(nearest)"
MODE_COLLECTOR = "collector"
MODE_SNAPSHOT = "snapshot"
MODE_NONE = "none"


@dataclass(frozen=True)
class LoadRow:
    """One row of the collector: the load and the used memory at a time."""

    time: datetime
    load1: float
    mem_used_kib: int


class CollectorCsv:
    """Reads the collector's files `load-<date>-<tag>.csv` of a directory; never writes."""

    def __init__(self, directory: Path) -> None:
        """Read from `directory`; a missing directory means no rows."""
        self._directory = directory

    def rows(self, first: datetime, last: datetime) -> list[LoadRow]:
        """Rows of every file of the days from `first` to `last` (UTC), any tag, ordered by time."""
        found: dict[datetime, LoadRow] = {}
        day = first.astimezone(UTC).date()
        while day <= last.astimezone(UTC).date():
            for path in sorted(self._directory.glob(f"load-{day.isoformat()}-*.csv")):
                for row in self._read(path):
                    found[row.time] = row
            day += timedelta(days=1)
        return [found[time] for time in sorted(found)]

    @staticmethod
    def _read(path: Path) -> list[LoadRow]:
        rows: list[LoadRow] = []
        with path.open(newline="", encoding="utf-8") as stream:
            for fields in csv.reader(stream):
                try:
                    moment = datetime.fromisoformat(fields[0])
                    rows.append(LoadRow(moment, float(fields[1]), int(fields[3]) - int(fields[2])))
                except (ValueError, IndexError):
                    continue
        return rows


@dataclass(frozen=True)
class BlockLoad:
    """Mean and peak of the load and of the used memory of one block name."""

    load_mean: float
    load_peak: float
    mem_mean_kib: float | None
    mem_peak_kib: float | None
    mem_available_min_kib: float | None
    nearest: bool


class LoadJoin:
    """Per block name: the collector's rows in its spans, or the nearest rows, or the journal's snapshots."""

    def __init__(self, journal: Journal, collector: list[LoadRow]) -> None:
        """Choose the source: the collector if it has rows around the run, else the snapshots, else none."""
        self._journal = journal
        self._collector = collector
        margin = COLLECTOR_INTERVAL
        covered = any(journal.begin - margin <= row.time <= journal.end + margin for row in collector)
        snapshots = journal.snapshots()
        if covered:
            self._mode = MODE_COLLECTOR
        elif snapshots:
            self._mode = MODE_SNAPSHOT
        else:
            self._mode = MODE_NONE

    @property
    def mode(self) -> str:
        """`collector`, `snapshot` or `none`."""
        return self._mode

    def for_block(self, name: str) -> BlockLoad | None:
        """Load of a block name over all its spans, or None when there is nothing to show."""
        spans = [span for span in self._journal.spans if span.name == name]
        if self._mode == MODE_COLLECTOR:
            return self._from_collector(spans)
        if self._mode == MODE_SNAPSHOT:
            return self._from_snapshots(spans)
        return None

    def _from_collector(self, spans: list[BlockSpan]) -> BlockLoad | None:
        inside = [row for row in self._collector if any(span.contains(row.time) for span in spans)]
        nearest = not inside
        rows = inside or self._nearest(spans)
        if not rows:
            return None
        loads = [row.load1 for row in rows]
        mems = [float(row.mem_used_kib) for row in rows]
        return BlockLoad(sum(loads) / len(loads), max(loads), sum(mems) / len(mems), max(mems), None, nearest)

    def _nearest(self, spans: list[BlockSpan]) -> list[LoadRow]:
        chosen: dict[datetime, LoadRow] = {}
        for span in spans:
            for edge in (span.begin, span.end):
                row = min(self._collector, key=lambda r: abs((r.time - edge).total_seconds()))
                chosen[row.time] = row
        return list(chosen.values())

    def _from_snapshots(self, spans: list[BlockSpan]) -> BlockLoad | None:
        loads: list[float] = []
        available: list[float] = []
        for row in self._journal.snapshots():
            if not any(span.contains(row.time) for span in spans):
                continue
            values = self._parse(row)
            if values is not None:
                loads.append(values[0])
                available.append(values[1])
        if not loads:
            return None
        return BlockLoad(sum(loads) / len(loads), max(loads), None, None, min(available), False)

    @staticmethod
    def _parse(row: JournalRow) -> tuple[float, float] | None:
        fields = dict(part.split("=", 1) for part in row.result.split() if "=" in part)
        try:
            return float(fields["load1"]), float(fields["mem_available_kib"])
        except (KeyError, ValueError):
            return None

    def header(self) -> list[str]:
        """Column names of the load part of the block table."""
        if self._mode == MODE_SNAPSHOT:
            return ["snapshot load1 mean", "load1 peak", "mem_avail min MiB"]
        return ["load1 mean", "load1 peak", "mem_used mean MiB", "mem_used peak MiB"]

    def cells(self, name: str) -> list[str]:
        """Cells of the load part for a block name; `n/a` when nothing is known."""
        width = len(self.header())
        load = self.for_block(name)
        if load is None:
            return [NOT_AVAILABLE] * width
        mark = f" {NEAREST_MARK}" if load.nearest else ""
        first = f"{load.load_mean:.2f}{mark}"
        if self._mode == MODE_SNAPSHOT:
            return [first, f"{load.load_peak:.2f}", self._mib(load.mem_available_min_kib)]
        return [first, f"{load.load_peak:.2f}", self._mib(load.mem_mean_kib), self._mib(load.mem_peak_kib)]

    @staticmethod
    def _mib(kib: float | None) -> str:
        return NOT_AVAILABLE if kib is None else f"{kib / KIB_PER_MIB:.0f}"
