"""Stages: observations and setup that the orchestrator triggers between checks.

Usage inside the test container: python -m acceptance.stages <stage>
"""

from __future__ import annotations

import json
import secrets
import sys
import time

from acceptance.account import SecretFiles, ThrowawayAccount
from acceptance.config import DeployDefaults, Settings
from acceptance.contracts import ContractKind, ContractValidator, ContractViolationError, ValidationLedger
from acceptance.history import HistoryQuery
from acceptance.kafka import TopicTap, TopicWatermark, ValidatedView
from acceptance.observations import ObservationStore
from acceptance.rabbit import MALFORMED_COMMAND, ObservationQueue, RabbitManagement, decode_message
from acceptance.rest import CandleApi, GatewayApi
from acceptance.runs import RunApi

SNAPSHOT_SIZE = 300
MUTATED_LINE = 500
MEASURE_RUN_FILE = "measure-run.json"
SWEEP_TIMEOUT_S = 900.0
SWEEP_POLL_S = 1.0
SWEPT_TOPICS = {
    "market.candles.v1": ContractKind.CANDLE_MESSAGE,
    "strategy.events.v1": ContractKind.STRATEGY_EVENT_MESSAGE,
    "strategy.runs.v1": ContractKind.RUN_MESSAGE,
}
SNAPSHOT_FILE = "candles-seed42-first300.json"
RABBIT_QUEUE_FILE = "rabbit-observation-queue.json"
RABBIT_DRAINED_FILE = "rabbit-drained.json"
ADMIN_ACCOUNT = "admin"
COMMAND_SOURCE = "rabbitmq:run.commands"
STATUS_SOURCE = "rabbitmq:run.status"
EXCHANGE_KINDS = {"run.commands": ContractKind.RUN_COMMAND, "run.status": ContractKind.RUN_STATUS}
EXCHANGE_SOURCES = {"run.commands": COMMAND_SOURCE, "run.status": STATUS_SOURCE}


class Stages:
    """The stages of the acceptance run."""

    def __init__(self, settings: Settings) -> None:
        """Wire the collaborators of the stages."""
        self._settings = settings
        self._validator = ContractValidator(
            settings.contracts_dir, ValidationLedger(settings.data_dir / "validation.jsonl")
        )
        self._history = HistoryQuery(DeployDefaults(settings.deploy_defaults_file))
        self._store = ObservationStore(settings.data_dir)
        self._secrets = SecretFiles(settings.secrets_dir)

    def snapshot_history(self) -> None:
        """AC-I1-06, before the restart: the first 300 candles of the history."""
        self._validator.enter_scope("AC-I1-06")
        api = CandleApi(self._settings.web_url, self._validator, "rest:snapshot")
        response = api.candles(self._history.first_candles(SNAPSHOT_SIZE))
        self._store.write(SNAPSHOT_FILE, {"status": response.status_code, "items": response.items})

    def topic_mark(self) -> None:
        """Remember where market.candles.v1 ends now (NC-I3-01: nothing is published afterwards)."""
        end = TopicWatermark(self._settings.kafka_bootstrap, "market.candles.v1").end()
        self._store.write("topic-mark-candles.json", {"end": end})

    def copy_fixture(self) -> None:
        """AC-I3-02: a copy of the fixture directory in which one price of one row differs."""
        target = self._settings.data_dir / "fixture-copy"
        target.mkdir(parents=True, exist_ok=True)
        for name in ("GBPUSD_M1_utc.csv", "EURUSD_M1_utc.csv"):
            (target / name).write_bytes((self._settings.fixture_dir / name).read_bytes())
        lines = (target / "EURUSD_M1_utc.csv").read_text(encoding="utf-8").splitlines()
        time_text, open_, high, low, close = lines[MUTATED_LINE].split(",")
        new_close = low if close == high else high
        lines[MUTATED_LINE] = ",".join([time_text, open_, high, low, new_close])
        (target / "EURUSD_M1_utc.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
        self._store.write(
            "imp-mutation.json", {"time": time_text, "old_close": close, "new_close": new_close}
        )
        (self._settings.data_dir / "fixture-copy-time.txt").write_text(time_text, encoding="utf-8")

    def rabbit_create(self) -> None:
        """Create the test-only queue and its account (AC-I2-13); remembered for the later stages."""
        admin = self._admin()
        queue = ObservationQueue(admin, self._settings.rabbitmq_management_url, secrets.token_urlsafe(24))
        queue.create()
        self._store.write(
            RABBIT_QUEUE_FILE, {"account": queue.account, "queue": queue.queue, "password": queue.password}
        )

    def rabbit_drain(self) -> None:
        """Take every observed message, validate it against its schema, and record the totals."""
        self._validator.enter_scope("AC-I2-13")
        queue = self._queue()
        counts = dict.fromkeys(EXCHANGE_SOURCES.values(), 0)
        invalid: list[str] = []
        for message in queue.drain():
            if message.body.startswith(MALFORMED_COMMAND):
                continue  # NC-I2-06 published it invalid on purpose
            source = EXCHANGE_SOURCES[message.exchange]
            try:
                self._validator.validate(
                    EXCHANGE_KINDS[message.exchange], decode_message(message.body), source
                )
                counts[source] += 1
            except (ContractViolationError, ValueError) as problem:
                invalid.append(f"{source}: {problem}")
        previous = (
            self._store.read(RABBIT_DRAINED_FILE)
            if (self._settings.data_dir / RABBIT_DRAINED_FILE).exists()
            else None
        )
        if previous is not None:
            counts = {source: counts[source] + previous["counts"][source] for source in counts}
            invalid = previous["invalid"] + invalid
        self._store.write(RABBIT_DRAINED_FILE, {"counts": counts, "invalid": invalid})

    def rabbit_remove(self) -> None:
        """Delete the test queue and account."""
        self._queue().remove()

    def kafka_sweep(self) -> None:
        """Validate everything the three topics still hold (AC-I2-13)."""
        self._validator.enter_scope("AC-I2-13")
        for topic, kind in SWEPT_TOPICS.items():
            tap = TopicTap(self._settings.kafka_bootstrap, topic, from_beginning=True)
            tap.start()
            try:
                view = ValidatedView(tap, kind, self._validator)
                deadline = time.monotonic() + SWEEP_TIMEOUT_S
                while len(view.refresh()) < tap.backlog and time.monotonic() < deadline:
                    time.sleep(SWEEP_POLL_S)
            finally:
                tap.stop()

    def ensure_run(self) -> None:
        """Start a run (unless one is active) and wait for its first stored event."""
        api = GatewayApi(self._settings.web_url, self._validator, "rest:web")
        api.login(ThrowawayAccount.from_directory(self._settings.account_dir))
        run = RunApi(api).ensure_running(minimum_events=1)
        self._store.write(MEASURE_RUN_FILE, {"run_id": run["run_id"], "created_at": run["created_at"]})

    def _admin(self) -> RabbitManagement:
        return RabbitManagement(
            self._settings.rabbitmq_management_url,
            ADMIN_ACCOUNT,
            self._secrets.read("rabbitmq_admin_password"),
        )

    def _queue(self) -> ObservationQueue:
        saved = json.loads((self._settings.data_dir / RABBIT_QUEUE_FILE).read_text(encoding="utf-8"))
        return ObservationQueue.restore(
            self._admin(),
            self._settings.rabbitmq_management_url,
            saved["account"],
            saved["queue"],
            saved["password"],
        )


class StageCli:
    """Dispatches `python -m acceptance.stages <stage>`."""

    def __init__(self, stages: Stages) -> None:
        """Dispatch to stages."""
        self._commands = {
            "snapshot-history": stages.snapshot_history,
            "topic-mark": stages.topic_mark,
            "copy-fixture": stages.copy_fixture,
            "rabbit-create": stages.rabbit_create,
            "rabbit-drain": stages.rabbit_drain,
            "rabbit-remove": stages.rabbit_remove,
            "kafka-sweep": stages.kafka_sweep,
            "ensure-run": stages.ensure_run,
        }

    def run(self, arguments: list[str]) -> int:
        """Run the named stage; unknown names are an error of the orchestrator."""
        if len(arguments) != 1 or arguments[0] not in self._commands:
            sys.stderr.write(f"usage: stages {{{'|'.join(self._commands)}}}\n")
            return 2
        self._commands[arguments[0]]()
        return 0


if __name__ == "__main__":
    sys.exit(StageCli(Stages(Settings.from_environment())).run(sys.argv[1:]))
