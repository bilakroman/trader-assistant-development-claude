"""AC-I2-15 at the iteration gate: the facts of `make acceptance-measure` against the acceptance document.

AC-I2-15 (acceptance.md): "`make measure` after 10 minutes with an active run: every container has the limits
of `design.md`; none exceeds its memory limit; the table is saved". The host side (measure-check.sh) reads the
latest run of the stack, runs `make measure` and inspects the containers; this class compares the facts with
the conditions of the iteration 3 suite's test (checks/test_i2_infra.py::test_AC_I2_15, removed by T-I4-05).
"""

from __future__ import annotations

from collections.abc import Mapping

from acceptance.hostfacts import HostFacts
from acceptance.jsontypes import JsonObject
from acceptance.runs import parse_time
from acceptance.stackfacts import MeasureTable, StackInspection

# docs/design.md, table "Containers", with the changes of design-i3.md (design-i4.md: unchanged, 3376 MiB for
# the permanent containers): (memory limit in MiB, CPU limit).
LIMITS: Mapping[str, tuple[float, float]] = {
    "kafka": (640, 1.0),
    "kafka-init": (256, 0.5),
    "postgres": (384, 0.5),
    "rabbitmq": (320, 0.5),
    "rabbitmq-init": (64, 0.25),
    "redis": (64, 0.25),
    "market-data": (128, 0.5),
    "strategy-execution": (384, 1.0),
    "strategy-management": (160, 0.5),
    "strategy-management-worker": (96, 0.25),
    "strategy-outcomes": (160, 0.5),
    "strategy-outcomes-worker": (96, 0.25),
    "gateway": (192, 0.5),
    "web": (48, 0.25),
    "prometheus": (192, 0.5),
    "loki": (192, 0.5),
    "alloy": (128, 0.25),
    "grafana": (192, 0.5),
}
MEASURE_RUN_AGE_S = 600
MILLISECONDS_PER_SECOND = 1000
RUN_FILE = "run-latest.json"
STARTED_FILE = "measure-started-epoch-ms.txt"
TABLE_FILE = "measure.md"
INSPECT_FILE = "inspect.json"
EXIT_FILE = "measure.exit"


class MeasureVerdict:
    """The problems of one measurement; none when AC-I2-15 passes."""

    def __init__(self, facts: HostFacts) -> None:
        """Judge the facts written by measure-check.sh."""
        self._facts = facts

    def problems(self) -> list[str]:
        """Every violated condition, in words."""
        problems: list[str] = []
        exit_code = self._facts.text(EXIT_FILE).strip()
        if exit_code != "0":
            problems.append(f"make measure exited with {exit_code}")
        problems += self._run_problems()
        inspection = StackInspection(self._facts.json_lines(INSPECT_FILE))
        table = MeasureTable(self._facts.text(TABLE_FILE))
        for service, (memory_mib, cpus) in LIMITS.items():
            problems += self._container_problems(service, memory_mib, cpus, inspection, table)
        return problems

    def _run_problems(self) -> list[str]:
        latest = self._facts.json(RUN_FILE)
        run = latest.get("run") if isinstance(latest, dict) else None
        if not isinstance(run, dict) or run.get("state") != "running":
            return [f"no active run when the measurement started: {run}"]
        started_s = int(self._facts.text(STARTED_FILE).strip()) / MILLISECONDS_PER_SECOND
        age_s = started_s - parse_time(str(run["created_at"])).timestamp()
        if age_s < MEASURE_RUN_AGE_S:
            return [f"the run was {age_s:.0f} s old when the measurement started, not 10 minutes"]
        return []

    @staticmethod
    def _container_problems(
        service: str, memory_mib: float, cpus: float, inspection: StackInspection, table: MeasureTable
    ) -> list[str]:
        container = inspection.containers.get(service)
        if container is None:
            return [f"{service}: no container in the stack"]
        problems = []
        if (container.memory_limit_mib, container.cpu_limit) != (memory_mib, cpus):
            problems.append(
                f"{service}: limits {container.memory_limit_mib} MiB / {container.cpu_limit} CPU, design "
                f"{memory_mib} MiB / {cpus} CPU"
            )
        state: JsonObject = container.document["State"]
        if state.get("OOMKilled"):
            problems.append(f"{service} was killed for memory")
        row = table.row_for(service)
        if row is None:
            return [*problems, f"{service} is missing in the measure table"]
        if (row.memory_limit_mib, row.cpu_limit) != (memory_mib, cpus):
            problems.append(f"{service}: the table shows {row}")
        if row.memory_max_mib is not None and row.memory_max_mib > memory_mib:
            problems.append(f"{service} used {row.memory_max_mib} MiB of {memory_mib} MiB")
        return problems
