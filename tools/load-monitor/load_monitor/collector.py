"""The collector: samples the host every few seconds and appends rows to the day's CSV file."""

from __future__ import annotations

import re
from datetime import UTC

from load_monitor.model import LoadMonitorError, LoadSample
from load_monitor.ports import Clock, ProcFiles, StopSignal
from load_monitor.storage import CsvLog, LoadFiles

MEMINFO_LINE = re.compile(r"^(\w+):\s+(\d+)", re.MULTILINE)


class ProcParser:
    """Turns the text of /proc/loadavg and /proc/meminfo into numbers."""

    def load1(self, loadavg: str) -> float:
        """Return the one-minute load average."""
        try:
            return float(loadavg.split()[0])
        except (ValueError, IndexError) as error:
            raise LoadMonitorError(f"cannot parse /proc/loadavg: {loadavg!r}") from error

    def memory(self, meminfo: str) -> dict[str, int]:
        """Return the fields of /proc/meminfo, in KiB."""
        return {name: int(value) for name, value in MEMINFO_LINE.findall(meminfo)}


class Sampler:
    """Takes one LoadSample from the host."""

    def __init__(self, files: ProcFiles, clock: Clock, parser: ProcParser) -> None:
        """Read through `files`, stamp with `clock`."""
        self._files = files
        self._clock = clock
        self._parser = parser

    def take(self) -> LoadSample:
        """Return the current load and memory."""
        load1 = self._parser.load1(self._files.loadavg())
        memory = self._parser.memory(self._files.meminfo())
        try:
            return LoadSample(
                time=self._clock.now().astimezone(UTC),
                load1=load1,
                mem_available_kib=memory["MemAvailable"],
                mem_total_kib=memory["MemTotal"],
                swap_used_kib=memory["SwapTotal"] - memory["SwapFree"],
            )
        except KeyError as error:
            raise LoadMonitorError(f"/proc/meminfo has no {error.args[0]} line") from error


class Collector:
    """Appends a sample every interval until it is asked to stop."""

    def __init__(
        self, sampler: Sampler, files: LoadFiles, clock: Clock, stop: StopSignal, interval_s: float
    ) -> None:
        """Collaborators: the sampler, the log directory, the clock and the stop signal."""
        self._sampler = sampler
        self._files = files
        self._clock = clock
        self._stop = stop
        self._interval_s = interval_s

    def run(self) -> None:
        """Write to the file of the day the collector started on until stopped.

        A running collector keeps its file when the day changes; the next start creates the new one.
        """
        self._files.ensure_directory()
        log = CsvLog(self._files.path_for(self._clock.now().astimezone(UTC).date()))
        while True:
            log.append(self._sampler.take())
            if self._stop.wait(self._interval_s):
                return
