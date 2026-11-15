"""Integration test of the service in the compose stack, driven by a stub candle producer.

Needs `make up` (kafka, kafka-init, strategy-execution); market-data is not needed.
"""

from __future__ import annotations

import http.client
import json
import os
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from confluent_kafka import Consumer, Producer, TopicPartition

from tests.support import ContractSchemas

pytestmark = pytest.mark.integration

BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP", "kafka:9092")
SERVICE_HOST = os.environ.get("STRATEGY_EXECUTION_HOST", "strategy-execution")
CANDLES_TOPIC = "market.candles.v1"
EVENTS_TOPIC = "strategy.events.v1"
STREAM_KEY = "EURUSD:M1"
READY_TIMEOUT_S = 90.0
EVENTS_TIMEOUT_S = 30.0
QUIET_PERIOD_S = 3.0
CANDLE_PACE_S = 0.05
CANDLE_COUNT = 10
FIRST_OPEN_TIME = datetime(2026, 1, 5, 0, 0, tzinfo=UTC)
SCHEMAS = ContractSchemas()


class ServiceHealth:
    """Reads the health endpoints of the service over the compose network."""

    def status(self, path: str) -> int:
        """Return the HTTP status of a GET, 0 when the service cannot be reached."""
        try:
            connection = http.client.HTTPConnection(SERVICE_HOST, 8080, timeout=3)
            connection.request("GET", path)
            return connection.getresponse().status
        except OSError:
            return 0

    def wait_ready(self) -> None:
        """Wait until `/health/ready` answers 200."""
        deadline = time.monotonic() + READY_TIMEOUT_S
        while time.monotonic() < deadline:
            if self.status("/health/ready") == 200:
                return
            time.sleep(1.0)
        raise AssertionError("strategy-execution did not become ready")


class StubCandleProducer:
    """Publishes schema-valid candles (one `candle.updated`, then `candle.closed`) at a fast pace."""

    def __init__(self) -> None:
        self._producer = Producer({"bootstrap.servers": BOOTSTRAP, "acks": "all", "enable.idempotence": True})
        self._sequence = int(time.time() * 1000)
        self.open_times: list[datetime] = []

    def publish_raw(self, value: bytes) -> None:
        """Send arbitrary bytes, for malformed-message tests."""
        self._producer.produce(CANDLES_TOPIC, key=STREAM_KEY.encode(), value=value)
        self._producer.flush(10.0)

    def publish_candles(self, count: int) -> None:
        """Publish `count` contiguous candles."""
        base = FIRST_OPEN_TIME + timedelta(minutes=int(time.time() // 60) % 100000)
        for index in range(count):
            open_time = base + timedelta(minutes=index)
            self.open_times.append(open_time)
            self._send("candle.updated", open_time, index)
            self._send("candle.closed", open_time, index)
            time.sleep(CANDLE_PACE_S)
        self._producer.flush(10.0)

    def _send(self, message_type: str, open_time: datetime, index: int) -> None:
        self._sequence += 1
        message = {
            "message_id": str(uuid.uuid4()),
            "type": message_type,
            "schema_version": 1,
            "produced_at": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "producer": "market-data",
            "payload": {
                "instrument": "EURUSD",
                "timeframe": "M1",
                "open_time": open_time.isoformat().replace("+00:00", "Z"),
                "open": "1.08000",
                "high": "1.08100",
                "low": "1.07900",
                "close": f"1.0{8000 + index}",
                "is_closed": message_type == "candle.closed",
                "source": "synthetic",
                "sequence": self._sequence,
            },
        }
        assert SCHEMAS.errors("candle-message.schema.json", message) == []
        self._producer.produce(CANDLES_TOPIC, key=STREAM_KEY.encode(), value=json.dumps(message).encode())


class EventReader:
    """Reads `strategy.events.v1` from the position it had when the reader was created."""

    def __init__(self) -> None:
        self._consumer = Consumer(
            {
                "bootstrap.servers": BOOTSTRAP,
                "group.id": f"it-{uuid.uuid4().hex[:12]}",
                "enable.auto.commit": False,
                "auto.offset.reset": "latest",
            }
        )
        partition = TopicPartition(EVENTS_TOPIC, 0)
        _, high = self._consumer.get_watermark_offsets(partition, timeout=10.0)
        partition.offset = high
        self._consumer.assign([partition])

    def read(self, expected: int) -> list[dict[str, Any]]:
        """Read until `expected` events arrived (or the timeout), then confirm that no more come."""
        events: list[dict[str, Any]] = []
        deadline = time.monotonic() + EVENTS_TIMEOUT_S
        while len(events) < expected and time.monotonic() < deadline:
            events.extend(self._poll(1.0))
        quiet_until = time.monotonic() + QUIET_PERIOD_S
        while time.monotonic() < quiet_until:
            events.extend(self._poll(0.5))
        return events

    def close(self) -> None:
        self._consumer.close()

    def _poll(self, timeout_s: float) -> list[dict[str, Any]]:
        record = self._consumer.poll(timeout_s)
        if record is None or record.error() is not None:
            return []
        value = record.value()
        assert isinstance(value, bytes)
        return [json.loads(value)]


def run_ten_candles() -> tuple[list[dict[str, Any]], list[datetime]]:
    health = ServiceHealth()
    health.wait_ready()
    reader = EventReader()
    producer = StubCandleProducer()
    try:
        producer.publish_candles(CANDLE_COUNT)
        messages = reader.read(expected=2)
    finally:
        reader.close()
    return messages, producer.open_times


def assert_two_valid_markers(messages: list[dict[str, Any]], open_times: list[datetime]) -> None:
    assert len(messages) == 2, f"expected exactly 2 events, got {len(messages)}"
    for message in messages:
        assert SCHEMAS.errors("strategy-event-message.schema.json", message) == []
        assert message["message_id"] == message["payload"]["event_id"]
    payloads = [message["payload"] for message in messages]
    assert payloads[1]["sequence"] == payloads[0]["sequence"] + 1
    assert len({p["run_id"] for p in payloads}) == 1
    expected_times = [open_times[4], open_times[9]]
    actual_times = [datetime.fromisoformat(p["event_time"]) for p in payloads]
    assert actual_times == expected_times
    assert [int(p["content"]["text"]) % 5 for p in payloads] == [0, 0]
    for payload in payloads:
        assert payload["event_id"] == str(uuid.uuid5(uuid.UUID(payload["run_id"]), str(payload["sequence"])))


def test_ten_candles_produce_exactly_two_valid_events() -> None:
    messages, open_times = run_ten_candles()

    assert_two_valid_markers(messages, open_times)


def test_malformed_message_does_not_stop_the_run() -> None:
    health = ServiceHealth()
    health.wait_ready()
    reader = EventReader()
    producer = StubCandleProducer()
    try:
        producer.publish_raw(b"this is not a candle message")
        assert health.status("/health/ready") == 200
        producer.publish_candles(CANDLE_COUNT)
        messages = reader.read(expected=2)
    finally:
        reader.close()

    assert_two_valid_markers(messages, producer.open_times)
    assert health.status("/health/ready") == 200
