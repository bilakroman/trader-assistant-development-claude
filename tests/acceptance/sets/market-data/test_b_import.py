"""Import checks of the market-data set: AC-I3-02 and AC-I3-03.

The import command is `make import-histdata` against the set's project (sets/market-data/ops.sh);
market-data is stopped while it runs, as the owner stops the stack before importing. Same scenario and
conditions as the iteration 3 suite (run-fast.sh import_scenario, checks/test_i3_import.py::test_AC_I3_02,
test_AC_I3_03); the database facts are the same queries (lib-i3.sh db_dump). AC-I3-02 also asserts "memory
of the import container stays below its limit", which the old test did not: the host samples the cgroup of
each import container (memory.peak against memory.max, oom_kill) and records docker's `oom` events
(sets/market-data/ops.sh).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal

import pytest

from acceptance.importfacts import DatabaseDump, FixtureFile, ImportLine
from acceptance.marketset import CommandOutcome, MarketDataHost
from acceptance.setconfig import SetSettings

EURUSD_FILE = "EURUSD_M1_utc.csv"
GBPUSD_FILE = "GBPUSD_M1_utc.csv"
COPY_DIRECTORY = "fixture-copy"
INVALID_DIRECTORY = "invalid-run"
MUTATED_LINE = 500
# design-i3.md: market-data-import, 128 MiB.
IMPORT_MEMORY_LIMIT_BYTES = 128 * 1024 * 1024
REFUSING_REPLAY = {"MARKET_DATA_MODE": "replay", "REPLAY_CANDLES_PER_SECOND": "1"}


@dataclass(frozen=True)
class ImportScenario:
    """Everything the import scenario produced, in its order."""

    run1: CommandOutcome
    dump1: DatabaseDump
    run2: CommandOutcome
    dump2: DatabaseDump
    run3: CommandOutcome
    dump3: DatabaseDump
    mutated_close: Decimal
    stored_close: Decimal
    replace: CommandOutcome
    dump_replace: DatabaseDump
    invalid: CommandOutcome
    dump_invalid: DatabaseDump
    unset: CommandOutcome
    missing: CommandOutcome


class FixtureCopy:
    """A copy of the fixture directory in which one price of one EURUSD row differs (AC-I3-02)."""

    def __init__(self, set_settings: SetSettings) -> None:
        """Copy into the run's data directory, which the host sees too."""
        self._source = set_settings.fixture_dir
        self._target = set_settings.data_dir / COPY_DIRECTORY

    def write(self) -> tuple[str, Decimal]:
        """Write the copy; return the CSV time of the changed row and its new close."""
        self._target.mkdir(parents=True, exist_ok=True)
        for name in (GBPUSD_FILE, EURUSD_FILE):
            (self._target / name).write_bytes((self._source / name).read_bytes())
        lines = (self._target / EURUSD_FILE).read_text(encoding="utf-8").splitlines()
        time_text, open_, high, low, close = lines[MUTATED_LINE].split(",")
        new_close = low if close == high else high
        lines[MUTATED_LINE] = ",".join([time_text, open_, high, low, new_close])
        (self._target / EURUSD_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
        return time_text, Decimal(new_close)


class InvalidRunDirectory:
    """The invalid fixture files plus one valid file, in one directory (AC-I3-03)."""

    def __init__(self, set_settings: SetSettings) -> None:
        """Copy into the run's data directory."""
        self._invalid = set_settings.fixture_dir / "invalid"
        self._valid = set_settings.fixture_dir / GBPUSD_FILE
        self._target = set_settings.data_dir / INVALID_DIRECTORY

    def write(self) -> None:
        """Write the directory."""
        self._target.mkdir(parents=True, exist_ok=True)
        for path in [*sorted(self._invalid.glob("*_M1_utc.csv")), self._valid]:
            (self._target / path.name).write_bytes(path.read_bytes())


@pytest.fixture(scope="module")
def scenario(set_settings: SetSettings, market_host: MarketDataHost) -> ImportScenario:
    """Import twice, a changed copy, --replace, the invalid files, no directory and a missing directory."""
    market_host.stop()
    run1 = market_host.import_fixtures("imp-run1")
    dump1 = market_host.dump("db-run1")
    run2 = market_host.import_fixtures("imp-run2")
    dump2 = market_host.dump("db-run2")
    row_time, mutated_close = FixtureCopy(set_settings).write()
    run3 = market_host.import_run_directory("imp-run3", COPY_DIRECTORY)
    dump3 = market_host.dump("db-run3")
    stored_close = market_host.stored_close("db-run3", row_time)
    replace = market_host.import_fixtures_replacing("imp-replace")
    dump_replace = market_host.dump("db-replace")
    InvalidRunDirectory(set_settings).write()
    invalid = market_host.import_run_directory("imp-invalid", INVALID_DIRECTORY)
    dump_invalid = market_host.dump("db-invalid")
    unset = market_host.import_without_directory("imp-unset")
    missing = market_host.import_missing_directory("imp-notdir")
    return ImportScenario(
        run1,
        dump1,
        run2,
        dump2,
        run3,
        dump3,
        mutated_close,
        stored_close,
        replace,
        dump_replace,
        invalid,
        dump_invalid,
        unset,
        missing,
    )


@pytest.mark.kind("behaviour")
def test_AC_I3_02_import_idempotent_and_replace(set_settings: SetSettings, scenario: ImportScenario) -> None:
    """Import twice, change one price, then --replace: counts, idempotence, import_files (AC-I3-02 a)."""
    eur = FixtureFile(set_settings.fixture_dir / EURUSD_FILE)
    gbp = FixtureFile(set_settings.fixture_dir / GBPUSD_FILE)
    for name, outcome in (
        ("imp-run1", scenario.run1),
        ("imp-run2", scenario.run2),
        ("imp-run3", scenario.run3),
        ("imp-replace", scenario.replace),
    ):
        assert outcome.exit_code == 0, f"{name} exited {outcome.exit_code}:\n{outcome.output[-1500:]}"
    first = scenario.run1.output
    for fixture, file_name, instrument in ((eur, EURUSD_FILE, "EURUSD"), (gbp, GBPUSD_FILE, "GBPUSD")):
        line = ImportLine.find(first, file_name, instrument)
        assert line.rows_read == fixture.rows, (
            f"{file_name}: rows read {line.rows_read}, file has {fixture.rows}: {line.text}"
        )
        assert line.counts.get("inserted") == fixture.rows, (
            f"{file_name}: inserted {line.counts.get('inserted')}: {line.text}"
        )
    assert len([ln for ln in first.splitlines() if EURUSD_FILE in ln or "EURUSD" in ln]) >= 1
    run1, run2 = scenario.dump1, scenario.dump2
    assert run1.rows == {"EURUSD": eur.rows, "GBPUSD": gbp.rows}, f"rows after the first import: {run1.rows}"
    for file_name, instrument in ((EURUSD_FILE, "EURUSD"), (GBPUSD_FILE, "GBPUSD")):
        assert ImportLine.find(scenario.run2.output, file_name, instrument).says_unchanged, (
            f"second run, {file_name} is not unchanged:\n{scenario.run2.output}"
        )
    assert run2.checksums == run1.checksums and run2.rows == run1.rows, "the second import changed the table"
    third = ImportLine.find(scenario.run3.output, EURUSD_FILE, "EURUSD")
    assert (third.counts.get("updated"), third.counts.get("inserted", 0)) == (1, 0), (
        f"third run: {third.text}"
    )
    run3 = scenario.dump3
    assert run3.checksums["EURUSD"] != run1.checksums["EURUSD"] and run3.rows == run1.rows, (
        "one price did not change one row"
    )
    assert scenario.stored_close == scenario.mutated_close, (
        f"the changed price is not stored: {scenario.stored_close}"
    )
    replaced = scenario.dump_replace
    assert replaced.rows == run1.rows and replaced.checksums["EURUSD"] == run1.checksums["EURUSD"], (
        "after --replace the rows of the instrument do not equal the file"
    )
    for fixture, file_name in ((eur, EURUSD_FILE), (gbp, GBPUSD_FILE)):
        record = replaced.files.get(file_name)
        assert record is not None, f"import_files has no row for {file_name}: {sorted(replaced.files)}"
        assert (record.size_bytes, record.sha256, record.rows) == (
            fixture.size_bytes,
            fixture.sha256,
            fixture.rows,
        ), record
        assert (record.first_time, record.last_time) == (fixture.first_time, fixture.last_time), record
    assert len(replaced.files) == 2, f"import_files rows: {sorted(replaced.files)}"


@pytest.mark.kind("prod")
def test_AC_I3_02_import_memory_below_limit(scenario: ImportScenario) -> None:
    """Memory of the import container stays below its limit in each of the four imports (AC-I3-02 b)."""
    for name, outcome in (
        ("imp-run1", scenario.run1),
        ("imp-run2", scenario.run2),
        ("imp-run3", scenario.run3),
        ("imp-replace", scenario.replace),
    ):
        _assert_memory_below_limit(name, outcome)


def _assert_memory_below_limit(name: str, outcome: CommandOutcome) -> None:
    """The import container's cgroup peak stayed below its limit (128 MiB, design-i3.md); no OOM kill."""
    assert len(outcome.memory) == 1, f"{name}: import containers sampled: {outcome.memory}"
    memory = outcome.memory[0]
    assert memory.samples >= 1, f"{name}: the import container's memory was never sampled: {memory}"
    assert memory.limit_bytes == IMPORT_MEMORY_LIMIT_BYTES, f"{name}: memory limit {memory.limit_bytes}"
    assert memory.peak_bytes < memory.limit_bytes, (
        f"{name}: the import container reached its memory limit "
        f"({memory.peak_bytes} of {memory.limit_bytes} bytes)"
    )
    assert memory.oom_kills == 0 and not memory.oom_event, (
        f"{name}: the import container was OOM-killed: {memory}"
    )


@pytest.fixture
def refusing_replay(market_host: MarketDataHost) -> MarketDataHost:
    """market-data replaying EURUSD (at 1 candle per second, so it is still running during the import)."""
    market_host.configure_and_start(REFUSING_REPLAY)
    return market_host


@pytest.mark.kind("behaviour")
def test_AC_I3_03_import_failures(
    set_settings: SetSettings, scenario: ImportScenario, refusing_replay: MarketDataHost
) -> None:
    """Every invalid file is reported with file and line, stores nothing and stops no other file; no directory
    gives a clear message and starts no container; the import is refused while the replay runs."""
    expected: dict[str, dict[str, object]] = json.loads(
        (set_settings.fixture_dir / "invalid" / "expected-lines.json").read_text()
    )
    assert scenario.invalid.exit_code != 0, "the import with invalid files exited 0"
    output = scenario.invalid.output
    for instrument, entry in expected.items():
        file_name, line = f"{instrument}_M1_utc.csv", entry["line"]
        named = [text for text in output.splitlines() if file_name in text]
        assert any(re.search(rf"\b{line}\b", text) for text in named), (
            f"{entry['case']}: no message names {file_name} and line {line}:\n{output[-1500:]}"
        )
    assert "GBPUSD" in output and not re.search(r"GBPUSD.*(error|invalid|failed)", output, re.IGNORECASE), (
        f"the valid file of the same run was not imported:\n{output[-1500:]}"
    )
    stored = scenario.dump_invalid
    leftovers = set(expected) & set(stored.rows)
    assert not leftovers, f"invalid files left rows: {sorted(leftovers)}"
    assert not [name for name in stored.files if name.split("_")[0] in expected], (
        f"import_files: {sorted(stored.files)}"
    )
    for name, outcome in (("imp-unset", scenario.unset), ("imp-notdir", scenario.missing)):
        assert outcome.exit_code != 0, f"{name}: exit 0"
        assert "HISTDATA_DIR" in outcome.output, f"{name}: no message naming HISTDATA_DIR"
        assert outcome.import_containers == 0, f"{name}: an import container started"
    refused = refusing_replay.import_fixtures("imp-refused")
    assert refused.exit_code != 0, "the import ran while the replay was running"
    assert re.search(r"running|refus", refused.output, re.IGNORECASE), refused.output
