"""The report of one run: blocks with duration and share, slowest checks, unaccounted time."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from run_times.journal import Journal
from run_times.load import LoadJoin
from run_times.table import TextTable
from run_times.timeline import UNACCOUNTED, BlockTimeline

SLOWEST_CHECKS = 10
DURATION_LINE = re.compile(r"^\s*(\d+(?:\.\d+)?)s?\s+(setup|call|teardown)\s+(\S+)\s*$")
LOAD_HEADING_NOTE = (
    "load: collector rows by UTC time; (nearest) marks a block shorter than the collector interval"
)
SNAPSHOT_NOTE = "load: no collector rows in the run; values are the snapshots of the journal"
NONE_NOTE = "load: no collector rows and no snapshots in the journal"


@dataclass(frozen=True)
class CheckDuration:
    """The time of one phase of one check."""

    seconds: float
    phase: str
    test_id: str


class DurationsFile:
    """The lines `<seconds> <phase> <test id>` of a run's `durations.txt`."""

    def __init__(self, text: str) -> None:
        """Keep the lines that have the form; the others (pytest headings) are ignored."""
        self._items = [
            CheckDuration(float(match.group(1)), match.group(2), match.group(3))
            for line in text.splitlines()
            if (match := DURATION_LINE.match(line))
        ]

    @classmethod
    def from_path(cls, path: Path) -> DurationsFile:
        """Read `path`; a missing file means no durations."""
        return cls(path.read_text(encoding="utf-8") if path.is_file() else "")

    def slowest(self, count: int) -> list[CheckDuration]:
        """Return the `count` longest items, longest first."""
        return sorted(self._items, key=lambda item: -item.seconds)[:count]

    def __len__(self) -> int:
        """Return the number of items."""
        return len(self._items)


class RunReport:
    """One run as text."""

    def __init__(self, label: str, journal: Journal, durations: DurationsFile) -> None:
        """Analyse `journal`; `label` is the run id or path shown in the heading."""
        self._label = label
        self._journal = journal
        self._durations = durations
        self._timeline = BlockTimeline(journal)

    @property
    def label(self) -> str:
        """The run id or path shown for this run."""
        return self._label

    @property
    def timeline(self) -> BlockTimeline:
        """The block times of the run."""
        return self._timeline

    def render(self, load: LoadJoin | None = None) -> str:
        """Return the report; with `load` the block table gets the load columns."""
        parts = [f"run {self._label}  total {self._timeline.total_seconds:.1f} s"]
        parts += [f"WARNING {problem}" for problem in self._journal.problems]
        parts += ["", self._blocks_table(load)]
        if load is not None:
            parts.append(self._load_note(load))
        parts += ["", self._checks_section()]
        return "\n".join(parts)

    def _blocks_table(self, load: LoadJoin | None) -> str:
        header = ["block", "n", "seconds", "share %"]
        table = TextTable(header + (load.header() if load is not None else []))
        pad = [] if load is None else [""] * len(load.header())
        for block in self._timeline.blocks:
            cells = [block.name, str(block.count), f"{block.seconds:.1f}", self._percent(block.seconds)]
            table.add(cells + (load.cells(block.name) if load is not None else pad))
        unaccounted = self._timeline.unaccounted_seconds
        row = [UNACCOUNTED, "", f"{unaccounted:.1f}", self._percent(unaccounted)]
        table.add(row + (["n/a"] * len(load.header()) if load is not None else pad))
        return table.render()

    def _percent(self, seconds: float) -> str:
        return f"{self._timeline.share(seconds):.1f}"

    @staticmethod
    def _load_note(load: LoadJoin) -> str:
        notes = {"collector": LOAD_HEADING_NOTE, "snapshot": SNAPSHOT_NOTE}
        return notes.get(load.mode, NONE_NOTE)

    def _checks_section(self) -> str:
        checks = self._journal.checks()
        results = {row.block: row.result for row in checks}
        counts = {name: sum(1 for row in checks if row.result == name) for name in ("pass", "fail", "skip")}
        lines = [
            f"checks: {len(checks)} (pass {counts['pass']}, fail {counts['fail']}, skip {counts['skip']})"
        ]
        lines += [f"  failed: {row.block}" for row in checks if row.result == "fail"]
        table = TextTable(["slowest checks", "phase", "seconds", "result"])
        for item in self._durations.slowest(SLOWEST_CHECKS):
            table.add([item.test_id, item.phase, f"{item.seconds:.2f}", results.get(item.test_id, "-")])
        lines.append(table.render() if len(self._durations) else "no durations.txt for this run")
        return "\n".join(lines)
