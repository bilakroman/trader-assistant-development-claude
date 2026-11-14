"""Value objects and aggregation of container resource samples."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

BINARY_UNITS = {"B": 1, "KIB": 1024, "MIB": 1024**2, "GIB": 1024**3, "TIB": 1024**4}
DECIMAL_UNITS = {"KB": 1000, "MB": 1000**2, "GB": 1000**3, "TB": 1000**4}
NANO_CPUS_PER_CPU = 1_000_000_000
BYTES_PER_MIB = 1024**2
_SIZE = re.compile(r"^\s*([0-9]*\.?[0-9]+)\s*([A-Za-z]+)\s*$")


class MeasureError(ValueError):
    """Input that the measurement cannot interpret."""


@dataclass(frozen=True)
class ByteSize:
    """An amount of memory in bytes."""

    value: int

    @classmethod
    def parse(cls, text: str) -> ByteSize:
        """Parse the `12.5MiB` / `1.2GB` notation of `docker stats`."""
        match = _SIZE.match(text)
        if match is None:
            raise MeasureError(f"not a size: {text!r}")
        unit = match.group(2).upper()
        factor = BINARY_UNITS.get(unit) or DECIMAL_UNITS.get(unit)
        if factor is None:
            raise MeasureError(f"unknown size unit in {text!r}")
        return cls(round(float(match.group(1)) * factor))

    def mebibytes(self) -> float:
        """Return the size in MiB."""
        return self.value / BYTES_PER_MIB


@dataclass(frozen=True)
class Limits:
    """Configured limits of a container; zero means unlimited."""

    memory_bytes: int
    nano_cpus: int

    def memory_text(self) -> str:
        """Render the memory limit in MiB or `none`."""
        return f"{self.memory_bytes / BYTES_PER_MIB:.0f}" if self.memory_bytes else "none"

    def cpu_text(self) -> str:
        """Render the CPU limit in CPUs or `none`."""
        return f"{self.nano_cpus / NANO_CPUS_PER_CPU:.2f}" if self.nano_cpus else "none"


@dataclass
class ContainerSeries:
    """All samples of one container."""

    name: str
    limits: Limits | None = None
    _memory: list[ByteSize] = field(default_factory=list)
    _cpu_percent: list[float] = field(default_factory=list)

    def add_sample(self, memory: ByteSize, cpu_percent: float) -> None:
        """Record one sample."""
        self._memory.append(memory)
        self._cpu_percent.append(cpu_percent)

    def has_samples(self) -> bool:
        """Tell whether the container was running during sampling."""
        return bool(self._memory)

    def memory_average_mib(self) -> float:
        """Average memory in MiB."""
        return sum(m.mebibytes() for m in self._memory) / len(self._memory)

    def memory_maximum_mib(self) -> float:
        """Maximum memory in MiB."""
        return max(m.mebibytes() for m in self._memory)

    def cpu_average_percent(self) -> float:
        """Average CPU in percent of one core."""
        return sum(self._cpu_percent) / len(self._cpu_percent)

    def cpu_maximum_percent(self) -> float:
        """Maximum CPU in percent of one core."""
        return max(self._cpu_percent)
