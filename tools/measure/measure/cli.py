"""Command line application: reads the sample stream on stdin, prints the table."""

from __future__ import annotations

from typing import TextIO

from measure.model import MeasureError
from measure.reader import StatsStreamReader
from measure.table import TableRenderer

EXIT_OK = 0
EXIT_FAILURE = 1


class Application:
    """Wires the reader and the renderer to the process streams."""

    def __init__(self, stdin: TextIO, stdout: TextIO, stderr: TextIO) -> None:
        """Take the streams to read from and write to."""
        self._stdin = stdin
        self._stdout = stdout
        self._stderr = stderr
        self._reader = StatsStreamReader()
        self._renderer = TableRenderer()

    def run(self) -> int:
        """Return the process exit code."""
        try:
            series = self._reader.read(self._stdin)
        except MeasureError as error:
            self._stderr.write(f"measure: {error}\n")
            return EXIT_FAILURE
        if not series:
            self._stderr.write("measure: no containers in the input\n")
            return EXIT_FAILURE
        self._stdout.write(self._renderer.render(series))
        return EXIT_OK
