"""The host side of the market-data set: operations of sets/market-data/ops.sh and the facts they leave."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from acceptance.bridge import HostBridge
from acceptance.hostfacts import HostFacts
from acceptance.importfacts import DatabaseDump

OPERATION_TIMEOUT_S = 420.0
CONFIGURE = "market-data-configure"
START = "market-data-start"
STOP = "market-data-stop"
RESTART = "market-data-restart"
STACK_RESTART = "market-data-stack-restart"
STACK_CLEAN = "market-data-stack-clean"
IMPORT = "market-data-import"
DUMP = "market-data-dump"
REPLAY_RESET = "market-data-replay-reset"
RUN_ONCE = "market-data-run"
CANDLE_FACTS = "market-data-candle-facts"
DROP_M3 = "market-data-drop-m3"
TIMEFRAME_TAG = "tf"
M1_TAG = "m1"
TIMEFRAME_FIELDS = 4
FIXTURES_DIRECTORY = "fixtures"
UNSET_DIRECTORY = "unset"
MISSING_DIRECTORY = "missing"
RUN_DIRECTORY_PREFIX = "run-"
CSV_TIME_SEPARATOR = " "
ARGUMENT_TIME_SEPARATOR = "T"
MEMORY_TAG = "memory"
MEMORY_FIELDS = 6
OOM_ACTION = "oom"
EVENT_FIELDS = 2


@dataclass(frozen=True)
class ImportMemory:
    """The memory of one import container, sampled from its cgroup (sets/market-data/ops.sh)."""

    container_id: str
    samples: int
    peak_bytes: int
    limit_bytes: int | None
    oom_kills: int
    oom_event: bool

    @classmethod
    def read(cls, facts: HostFacts, name: str) -> tuple[ImportMemory, ...]:
        """The containers of the import `name`: facts/<name>.memory, oom events from facts/<name>.events."""
        oom_ids = {
            fields[1]
            for fields in (line.split() for line in facts.text(f"{name}.events").splitlines())
            if len(fields) >= EVENT_FIELDS and fields[0] == OOM_ACTION
        }
        found = []
        for line in facts.text(f"{name}.memory").splitlines():
            fields = line.split()
            if len(fields) != MEMORY_FIELDS or fields[0] != MEMORY_TAG:
                raise AssertionError(f"{name}: unexpected memory line {line!r}")
            _, container_id, samples, peak, limit, oom_kills = fields
            found.append(
                cls(
                    container_id,
                    int(samples),
                    int(peak),
                    int(limit) if limit.isdigit() else None,
                    int(oom_kills),
                    container_id in oom_ids,
                )
            )
        return tuple(found)


@dataclass(frozen=True)
class CommandOutcome:
    """What a command run on the host (the import, a one-off market-data process) printed and returned."""

    exit_code: int
    output: str
    import_containers: int = 0
    memory: tuple[ImportMemory, ...] = ()


@dataclass(frozen=True)
class StoredCandles:
    """What the store holds for source histdata and EURUSD (ops.sh of the set, market-data-candle-facts)."""

    counts: dict[str, int]
    max_sequences: dict[str, int]
    m1_checksum: str

    @classmethod
    def read(cls, facts: HostFacts, name: str) -> StoredCandles:
        """Parse facts/<name>.txt."""
        counts: dict[str, int] = {}
        sequences: dict[str, int] = {}
        checksum = ""
        for line in facts.text(f"{name}.txt").splitlines():
            fields = line.split("|")
            if fields[0] == TIMEFRAME_TAG and len(fields) == TIMEFRAME_FIELDS:
                counts[fields[1]] = int(fields[2])
                sequences[fields[1]] = int(fields[3])
            elif fields[0] == M1_TAG and len(fields) == 2:
                checksum = fields[1]
            else:
                raise AssertionError(f"{name}: unexpected line of the candle facts {line!r}")
        return cls(counts, sequences, checksum)


class MarketDataHost:
    """Configures, starts and stops market-data of the set and runs its commands, through the host bridge."""

    def __init__(self, bridge: HostBridge, facts: HostFacts) -> None:
        """Use bridge for the operations and facts for what they leave behind."""
        self._bridge = bridge
        self._facts = facts

    def configure(self, settings: Mapping[str, str]) -> None:
        """From now on market-data runs with the set's defaults plus settings; created, not started."""
        self._bridge.perform(CONFIGURE, OPERATION_TIMEOUT_S, settings)

    def start(self) -> None:
        """Start market-data and wait until it is ready."""
        self._bridge.perform(START, OPERATION_TIMEOUT_S)

    def configure_and_start(self, settings: Mapping[str, str]) -> None:
        """Configure market-data and start it."""
        self.configure(settings)
        self.start()

    def stop(self) -> None:
        """Stop market-data (its container stays)."""
        self._bridge.perform(STOP, OPERATION_TIMEOUT_S)

    def restart(self) -> None:
        """Stop and start market-data with its configuration and wait until it is ready."""
        self._bridge.perform(RESTART, OPERATION_TIMEOUT_S)

    def stack_restart(self) -> None:
        """Stop market-data, PostgreSQL and Kafka and start them again, volumes kept (down && up)."""
        self._bridge.perform(STACK_RESTART, OPERATION_TIMEOUT_S)

    def stack_clean_start(self, settings: Mapping[str, str]) -> None:
        """Configure market-data and start the set's stack on an empty database (make clean && make up)."""
        self.configure(settings)
        self._bridge.perform(STACK_CLEAN, OPERATION_TIMEOUT_S)

    def import_fixtures(self, name: str) -> CommandOutcome:
        """`make import-histdata` of the fixture directory."""
        return self._import(name, FIXTURES_DIRECTORY, {})

    def import_run_directory(self, name: str, directory: str) -> CommandOutcome:
        """`make import-histdata` of a directory the checks wrote under the run's data directory."""
        return self._import(name, RUN_DIRECTORY_PREFIX + directory, {})

    def import_fixtures_replacing(self, name: str) -> CommandOutcome:
        """`make import-histdata IMPORT_ARGS=--replace` of the fixture directory."""
        return self._import(name, FIXTURES_DIRECTORY, {"IMPORT_REPLACE": "1"})

    def import_without_directory(self, name: str) -> CommandOutcome:
        """`make import-histdata` with HISTDATA_DIR unset."""
        return self._import(name, UNSET_DIRECTORY, {})

    def import_missing_directory(self, name: str) -> CommandOutcome:
        """`make import-histdata` with HISTDATA_DIR naming a path that is not a directory."""
        return self._import(name, MISSING_DIRECTORY, {})

    def dump(self, name: str) -> DatabaseDump:
        """Row counts and checksums of imported_candles per instrument and the rows of import_files."""
        self._bridge.perform(DUMP, OPERATION_TIMEOUT_S, {"DUMP_NAME": name})
        return DatabaseDump.read(self._facts, f"{name}.txt")

    def stored_close(self, name: str, csv_time: str) -> Decimal:
        """The stored close of the EURUSD row with the CSV time `csv_time` (a dump is taken as well)."""
        argument = csv_time.replace(CSV_TIME_SEPARATOR, ARGUMENT_TIME_SEPARATOR)
        self._bridge.perform(DUMP, OPERATION_TIMEOUT_S, {"DUMP_NAME": name, "ROW_TIME": argument})
        line = self._facts.text(f"{name}-row.txt").strip()
        assert line.startswith("row|"), f"the row {csv_time} is not stored: {line!r}"
        return Decimal(line.split("|")[1])

    def stored_candles(self, name: str) -> StoredCandles:
        """Counts and highest sequences per timeframe and the M1 checksum of the stored histdata candles."""
        self._bridge.perform(CANDLE_FACTS, OPERATION_TIMEOUT_S, {"FACT_NAME": name})
        return StoredCandles.read(self._facts, name)

    def drop_m3(self) -> None:
        """Stop market-data and delete every stored M3 candle (a store as iteration 3 left it)."""
        self._bridge.perform(DROP_M3, OPERATION_TIMEOUT_S)

    def replay_reset(self) -> None:
        """Stop market-data, `make replay-reset`, start market-data again."""
        self._bridge.perform(REPLAY_RESET, OPERATION_TIMEOUT_S)

    def run_once(self, name: str, settings: Mapping[str, str]) -> CommandOutcome:
        """A one-off market-data process with these settings changed; its output and exit code."""
        self._bridge.perform(RUN_ONCE, OPERATION_TIMEOUT_S, {"RUN_NAME": name, **settings})
        return CommandOutcome(int(self._facts.text(f"{name}.exit").strip()), self._facts.text(f"{name}.log"))

    def _import(self, name: str, directory: str, extra: Mapping[str, str]) -> CommandOutcome:
        self._bridge.perform(
            IMPORT, OPERATION_TIMEOUT_S, {"IMPORT_NAME": name, "IMPORT_DIR": directory, **extra}
        )
        return CommandOutcome(
            int(self._facts.text(f"{name}.exit").strip()),
            self._facts.text(f"{name}.log"),
            int(self._facts.text(f"{name}.containers").strip()),
            ImportMemory.read(self._facts, name),
        )
