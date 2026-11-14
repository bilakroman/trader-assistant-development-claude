"""Plain-text (Markdown) table of the measurement."""

from __future__ import annotations

from collections.abc import Sequence

from measure.model import ContainerSeries

HEADER = (
    "container",
    "mem avg MiB",
    "mem max MiB",
    "mem limit MiB",
    "cpu avg %",
    "cpu max %",
    "cpu limit",
)
NOT_RUNNING = "-"


class TableRenderer:
    """Renders container series as a Markdown table."""

    def render(self, series: Sequence[ContainerSeries]) -> str:
        """Return the table; containers without samples show `-` for usage."""
        rows = [HEADER, *(self._row(item) for item in series)]
        widths = [max(len(row[column]) for row in rows) for column in range(len(HEADER))]
        lines = [self._line(rows[0], widths), self._line(["-" * width for width in widths], widths)]
        lines.extend(self._line(row, widths) for row in rows[1:])
        return "\n".join(lines) + "\n"

    @staticmethod
    def _line(cells: Sequence[str], widths: Sequence[int]) -> str:
        return "| " + " | ".join(cell.ljust(width) for cell, width in zip(cells, widths, strict=True)) + " |"

    @staticmethod
    def _row(item: ContainerSeries) -> tuple[str, ...]:
        memory_limit = item.limits.memory_text() if item.limits else NOT_RUNNING
        cpu_limit = item.limits.cpu_text() if item.limits else NOT_RUNNING
        if not item.has_samples():
            return (item.name, NOT_RUNNING, NOT_RUNNING, memory_limit, NOT_RUNNING, NOT_RUNNING, cpu_limit)
        return (
            item.name,
            f"{item.memory_average_mib():.1f}",
            f"{item.memory_maximum_mib():.1f}",
            memory_limit,
            f"{item.cpu_average_percent():.1f}",
            f"{item.cpu_maximum_percent():.1f}",
            cpu_limit,
        )
