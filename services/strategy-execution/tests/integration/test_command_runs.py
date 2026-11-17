"""Integration test of command-driven runs against the compose RabbitMQ, Kafka and market-data.

Needs `make up` (the whole stack, with market-data publishing candles) and the secrets mounted at /run/secrets
(`make integration-strategy-execution`). Commands are sent as `strategy-management`; statuses are read from a
copy queue.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from tests.integration.broker_access import (
    CANDLES_TOPIC,
    EVENTS_TOPIC,
    CommandSender,
    ExecutorEndpoint,
    StatusSpy,
    TopicReader,
    parse_time,
)
from tests.support import ContractSchemas

pytestmark = pytest.mark.integration

SCHEMAS = ContractSchemas()
STATUS_TIMEOUT_S = 60.0
M5_CANDLES_PER_EVENT = 5
M5 = timedelta(minutes=5)
EVENT_TIMEOUT_S = 240.0
QUIET_AFTER_STOP_S = 25.0


def command(
    command_type: str, run_id: uuid.UUID, command_id: uuid.UUID | None = None, **fields: str
) -> dict[str, Any]:
    """Build a schema-valid command."""
    message: dict[str, Any] = {
        "command_id": str(command_id or uuid.uuid4()),
        "type": command_type,
        "schema_version": 1,
        "issued_at": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "producer": "strategy-management",
        "run_id": str(run_id),
        **fields,
    }
    assert SCHEMAS.errors("run-command.schema.json", message) == []
    return message


def start_command(
    run_id: uuid.UUID, command_id: uuid.UUID | None = None, strategy: str = "every-fifth-candle"
) -> dict[str, Any]:
    return command(
        "run.start",
        run_id,
        command_id,
        strategy_id=strategy,
        instrument="EURUSD",
        timeframe="M5",
        mode="live",
    )


class Harness:
    """Sender, status spy and endpoint of one test."""

    def __init__(self) -> None:
        self.endpoint = ExecutorEndpoint()
        self.endpoint.wait_ready()
        self.spy = StatusSpy()
        self.sender = CommandSender()

    def send(self, message: dict[str, Any]) -> None:
        self.sender.send(json.dumps(message).encode())

    def close(self) -> None:
        self.sender.close()
        self.spy.close()


@pytest.fixture
def harness() -> Iterator[Harness]:
    instance = Harness()
    yield instance
    instance.close()


def assert_valid_statuses(messages: list[dict[str, Any]]) -> None:
    for message in messages:
        assert SCHEMAS.errors("run-status.schema.json", message) == [], message


def test_the_executor_is_ready_with_no_run(harness: Harness) -> None:
    assert harness.endpoint.get("/health/ready")[0] == 200
    assert harness.endpoint.metric("runs_active") == 0.0


def test_start_on_m5_emits_markers_on_every_fifth_closed_candle_and_stop_ends_them(harness: Harness) -> None:
    run_id, start_id, stop_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    candles, events = TopicReader(CANDLES_TOPIC), TopicReader(EVENTS_TOPIC)
    try:
        harness.send(start_command(run_id, start_id))
        statuses = harness.spy.wait_for(run_id, "running", STATUS_TIMEOUT_S)
        assert_valid_statuses(statuses)
        running = statuses[-1]
        assert running["command_id"] == str(start_id) and "reason" not in running

        # A repeated command_id yields the same status again and no second process.
        harness.send(start_command(run_id, start_id))
        again = harness.spy.wait_for(run_id, "running", STATUS_TIMEOUT_S)
        assert_valid_statuses(again)
        assert harness.endpoint.metric("runs_active") == 1.0
        assert harness.endpoint.metric('run_commands_total{result="duplicate",type="run.start"}') == 1.0

        deadline = time.monotonic() + EVENT_TIMEOUT_S
        while time.monotonic() < deadline and len(own_events(events, run_id)) < 2:
            candles.read(1.0)
            events.read(1.0)
        candles.read(3.0)  # the closing candle of the last event may still be in flight
        markers = own_events(events, run_id)
        assert len(markers) >= 2, "expected two MARKER events"
        assert_markers(markers[:2], candles.messages)

        harness.send(command("run.stop", run_id, stop_id))
        stopped = harness.spy.wait_for(run_id, "stopped", STATUS_TIMEOUT_S)
        assert_valid_statuses(stopped)
        assert (stopped[-1]["reason"], stopped[-1]["command_id"]) == ("user_request", str(stop_id))
        assert harness.endpoint.metric("runs_active") == 0.0

        events.read(1.0)
        count_at_stop = len(own_events(events, run_id))
        events.read(QUIET_AFTER_STOP_S)
        assert len(own_events(events, run_id)) == count_at_stop, "events arrived after the stop"
    finally:
        harness.send(command("run.stop", run_id))
        candles.close()
        events.close()


def own_events(reader: TopicReader, run_id: uuid.UUID) -> list[dict[str, Any]]:
    return [m for m in reader.messages if m["payload"]["run_id"] == str(run_id)]


def assert_markers(markers: list[dict[str, Any]], candle_messages: list[dict[str, Any]]) -> None:
    closed_m5 = {
        parse_time(m["payload"]["open_time"])
        for m in candle_messages
        if m["type"] == "candle.closed" and m["payload"]["timeframe"] == "M5"
    }
    for message in markers:
        assert SCHEMAS.errors("strategy-event-message.schema.json", message) == []
        assert message["message_id"] == message["payload"]["event_id"]
        payload = message["payload"]
        assert payload["type"] == "MARKER"
        assert payload["event_id"] == str(uuid.uuid5(uuid.UUID(payload["run_id"]), str(payload["sequence"])))
        assert parse_time(payload["event_time"]) in closed_m5
    first, second = (parse_time(m["payload"]["event_time"]) for m in markers)
    assert second - first == M5 * M5_CANDLES_PER_EVENT
    assert [m["payload"]["sequence"] for m in markers] == [1, 2]


def test_stop_of_an_unknown_run_is_answered_stopped(harness: Harness) -> None:
    run_id, stop_id = uuid.uuid4(), uuid.uuid4()

    harness.send(command("run.stop", run_id, stop_id))

    statuses = harness.spy.wait_for(run_id, "stopped", STATUS_TIMEOUT_S)
    assert_valid_statuses(statuses)
    assert (statuses[-1]["reason"], statuses[-1]["command_id"]) == ("user_request", str(stop_id))


def test_start_of_an_unknown_strategy_is_answered_failed_start_rejected(harness: Harness) -> None:
    run_id, start_id = uuid.uuid4(), uuid.uuid4()

    harness.send(start_command(run_id, start_id, strategy="no-such-strategy"))

    statuses = harness.spy.wait_for(run_id, "failed", STATUS_TIMEOUT_S)
    assert_valid_statuses(statuses)
    assert (statuses[-1]["reason"], statuses[-1]["command_id"]) == ("start_rejected", str(start_id))
    assert harness.endpoint.metric("runs_active") == 0.0


def test_invalid_command_is_dead_lettered_and_the_executor_stays_ready(harness: Harness) -> None:
    marker = uuid.uuid4().hex
    harness.sender.send(json.dumps({"type": "run.start", "note": marker}).encode())

    assert harness.spy.dead_letter(marker, 30.0) is True
    assert harness.endpoint.get("/health/ready")[0] == 200
