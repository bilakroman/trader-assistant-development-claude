"""The checker of the gate step AC-I2-15 (acceptance/measurecheck.py) on written facts, without Docker."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from acceptance.hostfacts import HostFacts
from acceptance.measurecheck import LIMITS, MeasureVerdict

MIB = 1024 * 1024
NANO_CPUS = 1_000_000_000
MEASURED_AT = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
PROJECT = "trader-assistant"


class MeasureFacts:
    """Facts as measure-check.sh writes them: a good measurement unless a test changes one part."""

    def __init__(self, directory: Path) -> None:
        """Write into directory."""
        self._directory = directory
        self.run_age = timedelta(minutes=11)
        self.run_state = "running"
        self.oom_killed: set[str] = set()
        self.memory_max: dict[str, float] = {}

    def write(self) -> HostFacts:
        """Write every fact file; return the facts."""
        created = (MEASURED_AT - self.run_age).strftime("%Y-%m-%dT%H:%M:%SZ")
        run = {"run": {"run_id": "r1", "state": self.run_state, "created_at": created}}
        (self._directory / "run-latest.json").write_text(json.dumps(run), encoding="utf-8")
        started_ms = int(MEASURED_AT.timestamp() * 1000)
        (self._directory / "measure-started-epoch-ms.txt").write_text(f"{started_ms}\n", encoding="utf-8")
        (self._directory / "measure.exit").write_text("0\n", encoding="utf-8")
        inspect = [self._inspect(service, memory, cpus) for service, (memory, cpus) in LIMITS.items()]
        (self._directory / "inspect.json").write_text(
            "\n".join(json.dumps(document) for document in inspect) + "\n", encoding="utf-8"
        )
        rows = [
            "| container | mem avg MiB | mem max MiB | mem limit MiB | cpu avg % | cpu max % | cpu limit |"
        ]
        rows += [self._row(service, memory, cpus) for service, (memory, cpus) in LIMITS.items()]
        (self._directory / "measure.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
        return HostFacts(self._directory)

    def _inspect(self, service: str, memory: float, cpus: float) -> dict[str, object]:
        return {
            "Config": {"Labels": {"com.docker.compose.service": service}},
            "HostConfig": {"Memory": int(memory * MIB), "NanoCpus": int(cpus * NANO_CPUS)},
            "State": {"OOMKilled": service in self.oom_killed, "Running": True},
        }

    def _row(self, service: str, memory: float, cpus: float) -> str:
        used = self.memory_max.get(service, memory / 2)
        return f"| {PROJECT}-{service}-1 | {used / 2:.1f} | {used:.1f} | {memory:.0f} | 1.0 | 2.0 | {cpus} |"


@pytest.mark.kind("tool")
def test_a_good_measurement_has_no_problem(tmp_path: Path) -> None:
    """Limits of design.md, memory below them, no OOM kill, a run of 11 minutes: no problem."""
    assert MeasureVerdict(MeasureFacts(tmp_path).write()).problems() == []


@pytest.mark.kind("tool")
def test_a_young_run_an_oom_kill_and_a_container_above_its_limit_are_problems(tmp_path: Path) -> None:
    """Each violated condition of AC-I2-15 is reported."""
    facts = MeasureFacts(tmp_path)
    facts.run_age = timedelta(minutes=9)
    facts.oom_killed = {"gateway"}
    facts.memory_max = {"web": 49.0}
    problems = MeasureVerdict(facts.write()).problems()
    assert any("not 10 minutes" in problem for problem in problems), problems
    assert "gateway was killed for memory" in problems, problems
    assert any(problem.startswith("web used 49.0 MiB") for problem in problems), problems


@pytest.mark.kind("tool")
def test_no_active_run_is_a_problem(tmp_path: Path) -> None:
    """The measurement needs an active run."""
    facts = MeasureFacts(tmp_path)
    facts.run_state = "stopped"
    problems = MeasureVerdict(facts.write()).problems()
    assert any(problem.startswith("no active run") for problem in problems), problems
