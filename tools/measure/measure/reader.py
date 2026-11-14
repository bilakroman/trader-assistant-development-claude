"""Parses the JSON-lines stream written by `sample.sh` into container series."""

from __future__ import annotations

import json
from collections.abc import Iterable

from measure.model import ByteSize, ContainerSeries, Limits, MeasureError


class StatsStreamReader:
    """Reads limit lines (from `docker inspect`) and sample lines (from `docker stats`)."""

    def read(self, lines: Iterable[str]) -> list[ContainerSeries]:
        """Return one series per container, in order of first appearance."""
        series: dict[str, ContainerSeries] = {}
        for number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            record = self._parse(line, number)
            name = str(record["Name"])
            current = series.setdefault(name, ContainerSeries(name))
            if "NanoCpus" in record:
                current.limits = Limits(int(str(record["MemoryLimitBytes"])), int(str(record["NanoCpus"])))
            else:
                memory = ByteSize.parse(str(record["MemUsage"]).split("/")[0])
                cpu = float(str(record["CPUPerc"]).rstrip("%"))
                current.add_sample(memory, cpu)
        return list(series.values())

    @staticmethod
    def _parse(line: str, number: int) -> dict[str, object]:
        try:
            record = json.loads(line)
        except json.JSONDecodeError as error:
            raise MeasureError(f"line {number} is not JSON: {error.msg}") from error
        if not isinstance(record, dict) or "Name" not in record:
            raise MeasureError(f"line {number} has no container name")
        return record
