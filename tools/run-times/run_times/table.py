"""Plain text tables."""

from __future__ import annotations


class TextTable:
    """Rows of text cells printed in aligned columns; the first column is left-aligned."""

    def __init__(self, header: list[str]) -> None:
        """Start a table with the column names."""
        self._rows: list[list[str]] = [header]

    def add(self, cells: list[str]) -> None:
        """Append a row with as many cells as the header."""
        if len(cells) != len(self._rows[0]):
            raise ValueError("a row must have as many cells as the header")
        self._rows.append(cells)

    def render(self) -> str:
        """Return the table as lines of text."""
        widths = [max(len(row[i]) for row in self._rows) for i in range(len(self._rows[0]))]
        lines = []
        for row in self._rows:
            cells = [row[0].ljust(widths[0])] + [cell.rjust(widths[i]) for i, cell in enumerate(row) if i]
            lines.append("  ".join(cells).rstrip())
        return "\n".join(lines)
