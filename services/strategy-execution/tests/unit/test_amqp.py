"""Unit tests of the command decoder, the status reporter and the command consumer."""

from __future__ import annotations

import copy
import json
import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from adapters.amqp_clients import Delivery
from adapters.amqp_status_reporter import STATUS_EXCHANGE, STATUS_ROUTING_KEY, AmqpStatusReporter
from adapters.run_command_decoder import MalformedCommandError, RunCommandDecoder
from application.clock import Clock
from application.commands import CommandResult, CommandType, StartRunCommand, StopRunCommand
from application.start_run import StartRun
from application.stop_run import StopRun
from application.strategy_catalog import StrategyCatalog
from domain.every_fifth_candle import EveryFifthCandle
from domain.run_status import ReportedState, RunStatusReport, StatusReason
from entrypoints.command_consumer import COMMAND_QUEUE, MAX_ATTEMPTS, RETRY_DELAY_S, CommandConsumer
from tests.fakes import FakeLauncher, RecordingMetrics, RecordingReporter
from tests.support import CONTRACTS_DIR, ContractSchemas

SCHEMAS = ContractSchemas()
COMMAND_SCHEMA = "run-command.schema.json"
STATUS_SCHEMA = "run-status.schema.json"
EXAMPLES = sorted((CONTRACTS_DIR / "examples").glob("*run-command*.json"))
START_EXAMPLE: dict[str, Any] = json.loads(
    (CONTRACTS_DIR / "examples" / "run-command.start.json").read_text()
)
STOP_EXAMPLE: dict[str, Any] = json.loads((CONTRACTS_DIR / "examples" / "run-command.stop.json").read_text())


def decodes(raw: bytes) -> bool:
    try:
        RunCommandDecoder().decode(raw)
    except MalformedCommandError:
        return False
    return True


def mutated(base: dict[str, Any], change: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
    message = copy.deepcopy(base)
    change(message)
    return message


START_MUTATIONS: dict[str, Callable[[dict[str, Any]], None]] = {
    "extra-field": lambda m: m.update(extra=1),
    "missing-timeframe": lambda m: m.pop("timeframe"),
    "missing-strategy": lambda m: m.pop("strategy_id"),
    "bad-timeframe": lambda m: m.update(timeframe="H4"),
    "timeframe-m2-not-in-contract": lambda m: m.update(timeframe="M2"),
    "bad-mode": lambda m: m.update(mode="paper"),
    "bad-instrument": lambda m: m.update(instrument="eurusd"),
    "bad-strategy-id": lambda m: m.update(strategy_id="Every_Fifth"),
    "wrong-producer": lambda m: m.update(producer="other"),
    "wrong-version": lambda m: m.update(schema_version=2),
    "boolean-version": lambda m: m.update(schema_version=True),
    "bad-command-id": lambda m: m.update(command_id="not-a-uuid"),
    "bad-run-id": lambda m: m.update(run_id="6f1c2a9e3b7d4c559a512d0f8e4b7c11"),
    "number-run-id": lambda m: m.update(run_id=7),
    "timestamp-without-z": lambda m: m.update(issued_at="2026-11-20T10:00:00+00:00"),
    "unknown-type": lambda m: m.update(type="run.pause"),
}
STOP_MUTATIONS: dict[str, Callable[[dict[str, Any]], None]] = {
    "extra-strategy": lambda m: m.update(strategy_id="every-fifth-candle"),
    "missing-run-id": lambda m: m.pop("run_id"),
    "wrong-producer": lambda m: m.update(producer="other"),
}


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_decoder_agrees_with_schema_on_contract_examples(path: Path) -> None:
    raw = path.read_bytes()

    assert decodes(raw) == SCHEMAS.is_valid(COMMAND_SCHEMA, json.loads(raw))
    assert decodes(raw) == (not path.name.startswith("invalid."))


def test_examples_are_found() -> None:
    assert len(EXAMPLES) >= 4


@pytest.mark.parametrize("name", sorted(START_MUTATIONS))
def test_decoder_agrees_with_schema_on_malformed_start_commands(name: str) -> None:
    message = mutated(START_EXAMPLE, START_MUTATIONS[name])

    assert SCHEMAS.is_valid(COMMAND_SCHEMA, message) is False
    assert decodes(json.dumps(message).encode()) is False


@pytest.mark.parametrize("name", sorted(STOP_MUTATIONS))
def test_decoder_agrees_with_schema_on_malformed_stop_commands(name: str) -> None:
    message = mutated(STOP_EXAMPLE, STOP_MUTATIONS[name])

    assert SCHEMAS.is_valid(COMMAND_SCHEMA, message) is False
    assert decodes(json.dumps(message).encode()) is False


@pytest.mark.parametrize("raw", [b"not json", b"[]", b"null", b""])
def test_decoder_rejects_non_objects(raw: bytes) -> None:
    assert decodes(raw) is False


def test_decoder_rejects_a_timestamp_that_is_not_a_date() -> None:
    message = mutated(START_EXAMPLE, lambda m: m.update(issued_at="yesterdayZ"))

    assert decodes(json.dumps(message).encode()) is False


def test_decoder_accepts_a_start_command_on_m3() -> None:
    message = mutated(START_EXAMPLE, lambda m: m.update(timeframe="M3"))

    start = RunCommandDecoder().decode(json.dumps(message).encode())

    assert isinstance(start, StartRunCommand)
    assert start.timeframe == "M3"


def test_decoder_builds_the_commands() -> None:
    decoder = RunCommandDecoder()

    start = decoder.decode(json.dumps(START_EXAMPLE).encode())
    stop = decoder.decode(json.dumps(STOP_EXAMPLE).encode())

    assert start == StartRunCommand(
        uuid.UUID(START_EXAMPLE["command_id"]),
        uuid.UUID(START_EXAMPLE["run_id"]),
        "every-fifth-candle",
        "EURUSD",
        "M5",
        "live",
    )
    assert stop == StopRunCommand(uuid.UUID(STOP_EXAMPLE["command_id"]), uuid.UUID(STOP_EXAMPLE["run_id"]))


def test_decoder_error_carries_the_command_id_when_it_can_be_read() -> None:
    message = mutated(START_EXAMPLE, lambda m: m.pop("timeframe"))

    with pytest.raises(MalformedCommandError) as caught:
        RunCommandDecoder().decode(json.dumps(message).encode())

    assert caught.value.command_id == START_EXAMPLE["command_id"]


class RecordingPublisher:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str, dict[str, Any]]] = []

    def publish(self, exchange: str, routing_key: str, body: bytes) -> None:
        self.messages.append((exchange, routing_key, json.loads(body)))


class FixedClock(Clock):
    def now(self) -> datetime:
        return datetime(2026, 11, 20, 10, 0, 1, 250000, tzinfo=UTC)


EXECUTOR_ID = uuid.UUID("0b1e1c88-2f7e-4a43-b7c1-6a9d3a5f1e10")
RUN_ID = uuid.UUID(START_EXAMPLE["run_id"])
COMMAND_ID = uuid.UUID(START_EXAMPLE["command_id"])


def reporter_for(publisher: RecordingPublisher) -> AmqpStatusReporter:
    return AmqpStatusReporter(publisher, EXECUTOR_ID, FixedClock(), logging.getLogger("test"))


@pytest.mark.parametrize(
    "status",
    [
        RunStatusReport(RUN_ID, ReportedState.RUNNING, None, COMMAND_ID),
        RunStatusReport(RUN_ID, ReportedState.STOPPED, StatusReason.USER_REQUEST, COMMAND_ID),
        RunStatusReport(RUN_ID, ReportedState.STOPPED, StatusReason.SHUTDOWN),
        RunStatusReport(RUN_ID, ReportedState.FAILED, StatusReason.PROCESS_EXITED, None, "exit code 1"),
        RunStatusReport(RUN_ID, ReportedState.FAILED, StatusReason.START_REJECTED, COMMAND_ID, "capacity"),
    ],
)
def test_every_run_status_message_is_valid_against_the_contract(status: RunStatusReport) -> None:
    publisher = RecordingPublisher()

    reporter_for(publisher).report(status)

    [(exchange, routing_key, message)] = publisher.messages
    assert (exchange, routing_key) == (STATUS_EXCHANGE, STATUS_ROUTING_KEY)
    assert SCHEMAS.errors(STATUS_SCHEMA, message) == []
    assert message["state"] == status.state.value
    assert message["executor_instance_id"] == str(EXECUTOR_ID)
    assert message["occurred_at"] == "2026-11-20T10:00:01.250Z"


def test_every_sent_run_status_is_logged_at_info_level_without_the_detail(
    caplog: pytest.LogCaptureFixture,
) -> None:
    status = RunStatusReport(
        RUN_ID, ReportedState.FAILED, StatusReason.START_REJECTED, COMMAND_ID, "secret detail"
    )

    with caplog.at_level(logging.INFO):
        reporter_for(RecordingPublisher()).report(status)

    [record] = caplog.records
    assert (record.levelno, record.getMessage()) == (logging.INFO, "run status sent")
    assert (record.run_id, record.state, record.reason) == (str(RUN_ID), "failed", "start_rejected")  # type: ignore[attr-defined]
    assert "secret detail" not in str(record.__dict__)


def test_executor_started_is_valid_against_the_contract() -> None:
    publisher = RecordingPublisher()

    reporter_for(publisher).announce_started()

    [(_, _, message)] = publisher.messages
    assert SCHEMAS.errors(STATUS_SCHEMA, message) == []
    assert message["type"] == "executor.started" and "run_id" not in message


def test_message_ids_are_unique() -> None:
    publisher = RecordingPublisher()
    reporter = reporter_for(publisher)

    reporter.announce_started()
    reporter.announce_started()

    assert publisher.messages[0][2]["message_id"] != publisher.messages[1][2]["message_id"]


class FakeChannel:
    """Records what the consumer asks of the AMQP session."""

    def __init__(self) -> None:
        self.is_open = True
        self.handler: Callable[[Delivery], None] | None = None
        self.queue: str | None = None
        self.acknowledged: list[int] = []
        self.rejected: list[tuple[int, bool]] = []
        self.rejected_later: list[tuple[int, float]] = []
        self.unsubscribed = False
        self.served: list[float] = []

    def subscribe(self, queue: str, handler: Callable[[Delivery], None]) -> None:
        self.queue, self.handler = queue, handler

    def unsubscribe(self) -> None:
        self.unsubscribed = True

    def acknowledge(self, tag: int) -> None:
        self.acknowledged.append(tag)

    def reject(self, tag: int, *, requeue: bool) -> None:
        self.rejected.append((tag, requeue))

    def reject_later(self, tag: int, delay_s: float) -> None:
        self.rejected_later.append((tag, delay_s))

    def process_events(self, time_limit_s: float) -> None:
        self.served.append(time_limit_s)

    def deliver(self, tag: int, body: bytes) -> None:
        assert self.handler is not None
        self.handler(Delivery(tag, body))


class Consumption:
    def __init__(self) -> None:
        self.channel = FakeChannel()
        self.reporter = RecordingReporter()
        self.metrics = RecordingMetrics()
        self.launcher = FakeLauncher()
        from application.run_registry import RunRegistry

        registry = RunRegistry()
        logger = logging.getLogger("test")
        catalog = StrategyCatalog({"every-fifth-candle": lambda parameters: EveryFifthCandle()})
        self.start_run = StartRun(registry, self.launcher, catalog, self.reporter, self.metrics, logger)
        self.stop_run = StopRun(registry, self.launcher, self.reporter, self.metrics, 1.0)
        self.consumer = CommandConsumer(
            self.channel, RunCommandDecoder(), self.start_run, self.stop_run, self.metrics, logger
        )


def test_consumer_is_ready_only_while_subscribed_on_an_open_connection() -> None:
    consumption = Consumption()
    assert consumption.consumer.is_ready() is False

    consumption.consumer.start()
    assert consumption.consumer.is_ready() is True
    assert consumption.channel.queue == COMMAND_QUEUE

    consumption.channel.is_open = False
    assert consumption.consumer.is_ready() is False


def test_consumer_stops_receiving_commands() -> None:
    consumption = Consumption()
    consumption.consumer.start()

    consumption.consumer.stop()

    assert consumption.channel.unsubscribed and consumption.consumer.is_ready() is False


def test_consumer_serves_the_connection() -> None:
    consumption = Consumption()

    consumption.consumer.serve(0.5)

    assert consumption.channel.served == [0.5]


def test_valid_start_command_is_delegated_and_acknowledged_after_processing() -> None:
    consumption = Consumption()
    consumption.consumer.start()

    consumption.channel.deliver(1, json.dumps(START_EXAMPLE).encode())

    assert consumption.launcher.launched == [RUN_ID]
    assert consumption.channel.acknowledged == [1]


def test_every_received_command_is_logged_at_info_level_with_its_ids_and_type(
    caplog: pytest.LogCaptureFixture,
) -> None:
    consumption = Consumption()
    consumption.consumer.start()

    with caplog.at_level(logging.INFO, logger="test"):
        consumption.channel.deliver(1, json.dumps(START_EXAMPLE).encode())
        consumption.channel.deliver(2, json.dumps(STOP_EXAMPLE).encode())

    received = [r for r in caplog.records if r.getMessage() == "command received"]
    assert [r.levelno for r in received] == [logging.INFO, logging.INFO]
    assert [r.command_type for r in received] == ["run.start", "run.stop"]  # type: ignore[attr-defined]
    assert received[0].command_id == START_EXAMPLE["command_id"]  # type: ignore[attr-defined]
    assert received[0].run_id == START_EXAMPLE["run_id"]  # type: ignore[attr-defined]
    assert "strategy_id" not in received[0].__dict__


def test_valid_stop_command_is_delegated_and_acknowledged() -> None:
    consumption = Consumption()
    consumption.consumer.start()

    consumption.channel.deliver(2, json.dumps(STOP_EXAMPLE).encode())

    assert consumption.reporter.reports[0].state is ReportedState.STOPPED
    assert consumption.channel.acknowledged == [2]


def test_invalid_message_is_dead_lettered_logged_and_does_not_stop_the_consumer(
    caplog: pytest.LogCaptureFixture,
) -> None:
    consumption = Consumption()
    consumption.consumer.start()
    invalid = mutated(START_EXAMPLE, lambda m: m.pop("timeframe"))

    with caplog.at_level(logging.ERROR):
        consumption.channel.deliver(3, json.dumps(invalid).encode())
        consumption.channel.deliver(4, json.dumps(START_EXAMPLE).encode())

    assert consumption.channel.rejected == [(3, False)]
    assert consumption.channel.acknowledged == [4]
    assert [r.command_id for r in caplog.records] == [START_EXAMPLE["command_id"]]  # type: ignore[attr-defined]
    assert (CommandType.UNKNOWN, CommandResult.INVALID) in consumption.metrics.commands


def test_failing_command_is_requeued_after_a_delay_then_dead_lettered_after_five_attempts() -> None:
    consumption = Consumption()
    consumption.consumer.start()

    def explode(command: StartRunCommand) -> None:
        raise RuntimeError("temporary failure")

    consumption.start_run.execute = explode  # type: ignore[method-assign]

    for attempt in range(MAX_ATTEMPTS):
        consumption.channel.deliver(10 + attempt, json.dumps(START_EXAMPLE).encode())

    assert consumption.channel.rejected_later == [(10 + n, RETRY_DELAY_S) for n in range(MAX_ATTEMPTS - 1)]
    assert consumption.channel.rejected == [(10 + MAX_ATTEMPTS - 1, False)]
    assert consumption.channel.acknowledged == []
