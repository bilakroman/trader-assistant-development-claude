"""Import and start-up checks of iteration 3: AC-I3-02, 03 and NC-I3-01, 03, 04, 05."""

from __future__ import annotations

import json
import re
from datetime import timedelta
from decimal import Decimal

from acceptance.candlereader import ImportedReader
from acceptance.config import Settings
from acceptance.hostfacts import HostFacts
from acceptance.importfacts import DatabaseDump, FixtureFile, ImportLine
from acceptance.jsontypes import JsonObject
from acceptance.kafka import TopicWatermark
from acceptance.observations import ObservationStore
from acceptance.oracle import CsvFixture, format_utc
from acceptance.rest import GatewayApi
from acceptance.stackconfig import StackConfig

EURUSD_FILE = "EURUSD_M1_utc.csv"
GBPUSD_FILE = "GBPUSD_M1_utc.csv"
INVALID_FILE = "USDJPY_M1_utc.csv"
CANDLES_TOPIC = "market.candles.v1"
MARK_FILE = "topic-mark-candles.json"
NC03_VARIABLES = ("MARKET_DATA_MODE", "REPLAY_ON_RESTART", "REPLAY_CANDLES_PER_SECOND")
SMALL_LIMIT = 100
UNREADY_EXIT = 2


def _exit(facts: HostFacts, operation: str) -> int:
    return facts.operation(operation).exit_code


def test_AC_I3_02(settings: Settings, host_facts: HostFacts, observations: ObservationStore) -> None:
    """Import twice, change one price, then --replace: counts, idempotence, import_files."""
    eur, gbp = (
        FixtureFile(settings.fixture_dir / EURUSD_FILE),
        FixtureFile(settings.fixture_dir / GBPUSD_FILE),
    )
    for operation in ("imp-run1", "imp-run2", "imp-run3", "imp-replace"):
        assert _exit(host_facts, operation) == 0, (
            f"{operation} exited {_exit(host_facts, operation)}:\n"
            f"{host_facts.text(operation + '.log')[-1500:]}"
        )
    first = host_facts.text("imp-run1.log")
    for fixture, name, instrument in ((eur, EURUSD_FILE, "EURUSD"), (gbp, GBPUSD_FILE, "GBPUSD")):
        line = ImportLine.find(first, name, instrument)
        assert line.rows_read == fixture.rows, (
            f"{name}: rows read {line.rows_read}, file has {fixture.rows}: {line.text}"
        )
        assert line.counts.get("inserted") == fixture.rows, (
            f"{name}: inserted {line.counts.get('inserted')}: {line.text}"
        )
    assert len([ln for ln in first.splitlines() if EURUSD_FILE in ln or "EURUSD" in ln]) >= 1
    run1, run2 = DatabaseDump.read(host_facts, "db-run1.txt"), DatabaseDump.read(host_facts, "db-run2.txt")
    assert run1.rows == {"EURUSD": eur.rows, "GBPUSD": gbp.rows}, f"rows after the first import: {run1.rows}"
    second = host_facts.text("imp-run2.log")
    for name, instrument in ((EURUSD_FILE, "EURUSD"), (GBPUSD_FILE, "GBPUSD")):
        assert ImportLine.find(second, name, instrument).says_unchanged, (
            f"second run, {name} is not unchanged:\n{second}"
        )
    assert run2.checksums == run1.checksums and run2.rows == run1.rows, "the second import changed the table"
    third = ImportLine.find(host_facts.text("imp-run3.log"), EURUSD_FILE, "EURUSD")
    assert (third.counts.get("updated"), third.counts.get("inserted", 0)) == (1, 0), (
        f"third run: {third.text}"
    )
    run3 = DatabaseDump.read(host_facts, "db-run3.txt")
    assert run3.checksums["EURUSD"] != run1.checksums["EURUSD"] and run3.rows == run1.rows, (
        "one price did not change one row"
    )
    changed = observations.read("imp-mutation.json")
    stored_close = Decimal(host_facts.text("db-run3-row.txt").strip().split("|")[1])
    assert stored_close == Decimal(changed["new_close"]), f"the changed price is not stored: {stored_close}"
    replaced = DatabaseDump.read(host_facts, "db-replace.txt")
    assert replaced.rows == run1.rows and replaced.checksums["EURUSD"] == run1.checksums["EURUSD"], (
        "after --replace the rows of the instrument do not equal the file"
    )
    for fixture, name in ((eur, EURUSD_FILE), (gbp, GBPUSD_FILE)):
        record = replaced.files.get(name)
        assert record is not None, f"import_files has no row for {name}: {sorted(replaced.files)}"
        assert (record.size_bytes, record.sha256, record.rows) == (
            fixture.size_bytes,
            fixture.sha256,
            fixture.rows,
        ), record
        assert (record.first_time, record.last_time) == (fixture.first_time, fixture.last_time), record
    assert len(replaced.files) == 2, f"import_files rows: {sorted(replaced.files)}"


def test_AC_I3_03(settings: Settings, host_facts: HostFacts) -> None:
    """Every invalid file is reported with file and line, stores nothing and stops no other file."""
    expected: dict[str, dict[str, object]] = json.loads(
        (settings.fixture_dir / "invalid" / "expected-lines.json").read_text()
    )
    assert _exit(host_facts, "imp-invalid") != 0, "the import with invalid files exited 0"
    output = host_facts.text("imp-invalid.log")
    for instrument, entry in expected.items():
        file_name, line = f"{instrument}_M1_utc.csv", entry["line"]
        named = [text for text in output.splitlines() if file_name in text]
        assert any(re.search(rf"\b{line}\b", text) for text in named), (
            f"{entry['case']}: no message names {file_name} and line {line}:\n{output[-1500:]}"
        )
    assert "GBPUSD" in output and not re.search(r"GBPUSD.*(error|invalid|failed)", output, re.IGNORECASE), (
        f"the valid file of the same run was not imported:\n{output[-1500:]}"
    )
    stored = DatabaseDump.read(host_facts, "db-invalid.txt")
    leftovers = set(expected) & set(stored.rows)
    assert not leftovers, f"invalid files left rows: {sorted(leftovers)}"
    assert not [name for name in stored.files if name.split("_")[0] in expected], (
        f"import_files: {sorted(stored.files)}"
    )
    for operation, hint in (("imp-unset", "HISTDATA_DIR"), ("imp-notdir", "HISTDATA_DIR")):
        assert _exit(host_facts, operation) != 0, f"{operation}: exit 0"
        assert hint in host_facts.text(f"{operation}.log"), f"{operation}: no message naming {hint}"
    assert host_facts.text("imp-containers.txt").split() == ["0"], (
        f"a container started: {host_facts.text('imp-containers.txt')}"
    )
    assert _exit(host_facts, "imp-refused") != 0, "the import ran while the replay was running"
    assert re.search(r"running|refus", host_facts.text("imp-refused.log"), re.IGNORECASE), host_facts.text(
        "imp-refused.log"
    )


def test_NC_I3_01(host_facts: HostFacts, settings: Settings, observations: ObservationStore) -> None:
    """Replay with nothing imported: the hint, exit code 2, nothing published, nothing ready."""
    state: JsonObject = json.loads(host_facts.text("nc01-state.json"))
    codes = state["exit_codes"]
    assert codes and set(codes) == {UNREADY_EXIT}, f"market-data exit codes {codes}"
    logs = host_facts.text("nc01-market-data.log")
    assert "make import-histdata" in logs, f"market-data log has no hint:\n{logs[-800:]}"
    assert "make import-histdata" in host_facts.text("nc01-up.log"), "make up did not print the hint"
    assert _exit(host_facts, "nc01-up") != 0, "make up reported success"
    for service in ("gateway", "web", "strategy-execution"):
        assert state["services"].get(service) not in ("healthy",), (
            f"{service} became ready: {state['services']}"
        )
    mark = TopicWatermark(settings.kafka_bootstrap, CANDLES_TOPIC)
    assert mark.end() == observations.read(MARK_FILE)["end"], "candles were published"


def test_NC_I3_03(host_facts: HostFacts) -> None:
    """Invalid MARKET_DATA_MODE, REPLAY_ON_RESTART or REPLAY_CANDLES_PER_SECOND stop market-data."""
    for variable in NC03_VARIABLES:
        operation = f"nc03-{variable}"
        assert _exit(host_facts, operation) != 0, f"{variable}: the service started with an invalid value"
        assert variable in host_facts.text(f"{operation}.log"), (
            f"{variable}: the message does not name it:\n{host_facts.text(operation + '.log')[-600:]}"
        )


def test_NC_I3_04(host_facts: HostFacts) -> None:
    """An unknown DEFAULT_STRATEGY_ID: no readiness, and the log lists the known ids."""
    assert host_facts.text("nc04-ready.txt").strip() == "not-ready", host_facts.text("nc04-ready.txt")
    logs = host_facts.text("nc04-strategy-management.log")
    for known in ("every-fifth-candle", "demo-buy", "demo-sell", "demo-message", "demo-h1-direction"):
        assert known in logs, f"the log does not list {known}:\n{logs[-800:]}"


def test_NC_I3_05_generator(internal_api: GatewayApi, stack_config: StackConfig) -> None:
    """The internal endpoint does not exist in generator mode."""
    assert stack_config.mode == "generator"
    reply = ImportedReader(internal_api, stack_config.instrument).reply(
        "M1", **{"from": "2026-01-05T00:00:00Z", "to": "2026-01-06T00:00:00Z"}
    )
    assert (reply.status_code, reply.body.get("code")) == (404, "NOT_FOUND"), (
        f"{reply.status_code} {reply.body}"
    )


def test_NC_I3_05_replay(internal_api: GatewayApi, stack_config: StackConfig, eurusd: CsvFixture) -> None:
    """Missing from or to: 400; a range above the limit: at most `limit` candles, the oldest first."""
    reader = ImportedReader(internal_api, stack_config.instrument)
    start, end = format_utc(eurusd.first_time), format_utc(eurusd.last_time + timedelta(minutes=1))
    for missing, params in (("from", {"to": end}), ("to", {"from": start})):
        reply = reader.reply("M1", **params)
        assert (reply.status_code, reply.body.get("code")) == (400, "VALIDATION_FAILED"), (
            f"without {missing}: {reply.status_code} {reply.body}"
        )
    reply = reader.reply("M1", **{"from": start, "to": end, "limit": str(SMALL_LIMIT)})
    assert reply.status_code == 200 and len(reply.items) == SMALL_LIMIT, (
        f"{reply.status_code}: {len(reply.items)} candles"
    )
    assert [item["open_time"] for item in reply.items] == [
        format_utc(row.open_time) for row in eurusd.rows[:SMALL_LIMIT]
    ], "the candles are not the oldest ones in time order"
