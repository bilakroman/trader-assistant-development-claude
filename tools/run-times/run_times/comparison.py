"""Blocks of two or more runs side by side."""

from __future__ import annotations

from run_times.report import RunReport
from run_times.table import TextTable
from run_times.timeline import UNACCOUNTED

MISSING = "-"
TOTAL = "run total"


class RunComparison:
    """The own time of every block name in each run, with the difference to the first run."""

    def __init__(self, reports: list[RunReport]) -> None:
        """Compare at least two runs; blocks are matched by name."""
        if len(reports) < 2:
            raise ValueError("a comparison needs at least two runs")
        self._reports = reports

    def render(self) -> str:
        """Return the table: a column per run and a difference column per later run."""
        first = self._reports[0]
        header = ["block"] + [report.label for report in self._reports]
        header += [f"diff {report.label} - {first.label}" for report in self._reports[1:]]
        table = TextTable(header)
        names: list[str] = []
        for report in self._reports:
            names += [b.name for b in report.timeline.blocks if b.name not in names]
        for name in names:
            table.add([name] + self._cells(self._seconds(name)))
        table.add([UNACCOUNTED] + self._cells([r.timeline.unaccounted_seconds for r in self._reports]))
        table.add([TOTAL] + self._cells([r.timeline.total_seconds for r in self._reports]))
        return "seconds of own time (no time counted twice)\n" + table.render()

    def _seconds(self, name: str) -> list[float | None]:
        values: list[float | None] = []
        for report in self._reports:
            match = [b.seconds for b in report.timeline.blocks if b.name == name]
            values.append(match[0] if match else None)
        return values

    @staticmethod
    def _cells(values: list[float | None] | list[float]) -> list[str]:
        shown = [MISSING if value is None else f"{value:.1f}" for value in values]
        base = values[0]
        for value in values[1:]:
            shown.append(MISSING if value is None or base is None else f"{value - base:+.1f}")
        return shown
