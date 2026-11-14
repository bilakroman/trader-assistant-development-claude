"""Unit tests of the measurement tool."""

from __future__ import annotations

import io

import pytest

from measure.cli import EXIT_FAILURE, EXIT_OK, Application
from measure.model import ByteSize, MeasureError
from measure.reader import StatsStreamReader

LIMITS = '{"Name":"proj-kafka-1","MemoryLimitBytes":671088640,"NanoCpus":1000000000}'
INIT_LIMITS = '{"Name":"proj-kafka-init-1","MemoryLimitBytes":268435456,"NanoCpus":500000000}'


def _sample(memory: str, cpu: str) -> str:
    return f'{{"Name":"proj-kafka-1","MemUsage":"{memory} / 640MiB","CPUPerc":"{cpu}"}}'


@pytest.mark.parametrize(
    ("text", "expected"),
    [("512B", 512), ("1KiB", 1024), ("12.5MiB", 13107200), ("1GiB", 1073741824), ("2MB", 2000000)],
)
def test_byte_size_parses_docker_notation(text: str, expected: int) -> None:
    assert ByteSize.parse(text).value == expected


def test_byte_size_rejects_garbage() -> None:
    with pytest.raises(MeasureError):
        ByteSize.parse("lots")


def test_reader_aggregates_samples_and_limits() -> None:
    lines = [LIMITS, INIT_LIMITS, _sample("100MiB", "10.00%"), _sample("300MiB", "30.00%")]

    kafka, init = StatsStreamReader().read(lines)

    assert (kafka.memory_average_mib(), kafka.memory_maximum_mib()) == (200.0, 300.0)
    assert (kafka.cpu_average_percent(), kafka.cpu_maximum_percent()) == (20.0, 30.0)
    assert kafka.limits is not None and kafka.limits.memory_text() == "640"
    assert not init.has_samples()


def test_reader_rejects_a_line_that_is_not_json() -> None:
    with pytest.raises(MeasureError):
        StatsStreamReader().read(["not json"])


def test_application_prints_a_table_with_limits() -> None:
    out, err = io.StringIO(), io.StringIO()
    stdin = io.StringIO("\n".join([LIMITS, INIT_LIMITS, _sample("100MiB", "10.00%")]) + "\n")

    code = Application(stdin, out, err).run()

    assert code == EXIT_OK
    table = out.getvalue()
    assert "proj-kafka-1" in table and "640" in table and "0.50" in table
    assert table.count("\n") == 4


def test_application_fails_on_empty_input() -> None:
    out, err = io.StringIO(), io.StringIO()

    code = Application(io.StringIO(""), out, err).run()

    assert code == EXIT_FAILURE
    assert "no containers" in err.getvalue()
