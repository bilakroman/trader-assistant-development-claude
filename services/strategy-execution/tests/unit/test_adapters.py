"""Unit tests of the adapters with fakes; schema checks use the authoritative /contracts."""

from __future__ import annotations

import copy
import http.client
import json
import logging
import uuid
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from confluent_kafka import TopicPartition

from adapters.candle_message_decoder import CandleMessageDecoder, MalformedMessageError
from adapters.event_message_encoder import StrategyEventEncoder
from adapters.json_logging import JsonLineFormatter
from adapters.kafka_clients import KafkaRecord
from adapters.kafka_event_publisher import KafkaEventPublisher
from adapters.kafka_live_candle_source import KafkaLiveCandleSource
from application.clock import Clock
from application.errors import EventPublishError
from application.http_metrics import HttpMetrics
from application.readiness import ReadinessCheck
from domain.every_fifth_candle import EveryFifthCandle
from domain.run import Run
from entrypoints.health_server import HealthServer
from tests.support import CONTRACTS_DIR, ContractSchemas, candle

SCHEMAS = ContractSchemas()
CANDLE_SCHEMA = "candle-message.schema.json"
EVENT_SCHEMA = "strategy-event-message.schema.json"
EXAMPLES = sorted((CONTRACTS_DIR / "examples").glob("*candle-message*.json"))
CLOSED_EXAMPLE: Message = json.loads((CONTRACTS_DIR / "examples" / "candle-message.closed.json").read_text())
RUN_ID = uuid.UUID("3fa85f64-5717-4562-b3fc-2c963f66afa6")


def decodes(raw: bytes) -> bool:
    try:
        CandleMessageDecoder().decode(raw)
    except MalformedMessageError:
        return False
    return True


Message = dict[str, Any]


def mutated(change: Callable[[Message], None]) -> Message:
    message: Message = copy.deepcopy(CLOSED_EXAMPLE)
    change(message)
    return message


def drop_payload_field(message: Message) -> None:
    del message["payload"]["close"]


MUTATIONS: dict[str, Callable[[Message], None]] = {
    "extra-message-field": lambda m: m.update(extra=1),
    "extra-payload-field": lambda m: m["payload"].update(extra=1),
    "missing-payload-field": drop_payload_field,
    "wrong-producer": lambda m: m.update(producer="other"),
    "wrong-version": lambda m: m.update(schema_version=2),
    "wrong-type": lambda m: m.update(type="candle.other"),
    "bad-message-id": lambda m: m.update(message_id="not-a-uuid"),
    "timestamp-without-z": lambda m: m["payload"].update(open_time="2026-01-05T05:00:00+00:00"),
    "bad-instrument": lambda m: m["payload"].update(instrument="eurusd"),
    "bad-timeframe": lambda m: m["payload"].update(timeframe="H1"),
    "bad-source": lambda m: m["payload"].update(source="fake"),
    "sequence-zero": lambda m: m["payload"].update(sequence=0),
    "sequence-string": lambda m: m["payload"].update(sequence="7"),
    "price-number": lambda m: m["payload"].update(high=1.5),
    "price-garbage": lambda m: m["payload"].update(low="abc"),
    "closed-flag-mismatch": lambda m: m["payload"].update(is_closed=False),
    "payload-not-object": lambda m: m.update(payload=[]),
}


def test_examples_are_found() -> None:
    assert len(EXAMPLES) >= 4


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_decoder_agrees_with_schema_on_contract_examples(path: Path) -> None:
    raw = path.read_bytes()

    assert decodes(raw) == SCHEMAS.is_valid(CANDLE_SCHEMA, json.loads(raw))
    assert decodes(raw) == (not path.name.startswith("invalid."))


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_decoder_agrees_with_schema_on_malformed_messages(name: str) -> None:
    message = mutated(MUTATIONS[name])

    assert SCHEMAS.is_valid(CANDLE_SCHEMA, message) is False
    assert decodes(json.dumps(message).encode()) is False


@pytest.mark.parametrize("raw", [b"not json", b"[]", b"null", b""])
def test_decoder_rejects_non_objects(raw: bytes) -> None:
    assert decodes(raw) is False


def test_decoder_builds_candle_with_decimal_prices() -> None:
    decoded = CandleMessageDecoder().decode(json.dumps(CLOSED_EXAMPLE).encode())

    assert str(decoded.close) == "1.08355"
    assert decoded.is_closed and decoded.sequence == 1505
    assert decoded.open_time == datetime(2026, 1, 5, 5, 0, tzinfo=UTC)


class FixedClock(Clock):
    def now(self) -> datetime:
        return datetime(2026, 11, 13, 10, 0, 10, 20000, tzinfo=UTC)


def marker_event(count: int = 1) -> list[object]:
    run = Run(RUN_ID, "every-fifth-candle", "EURUSD", "M1", {})
    run.start()
    strategy = EveryFifthCandle(n=1)
    return [run.assign(strategy.on_candle(candle(i))[0]) for i in range(count)]


def test_encoded_event_message_is_valid_against_the_contract() -> None:
    for event in marker_event(3):
        raw = StrategyEventEncoder().encode(event, FixedClock().now())  # type: ignore[arg-type]
        message = json.loads(raw)

        assert SCHEMAS.errors(EVENT_SCHEMA, message) == []
        assert message["message_id"] == message["payload"]["event_id"]
        assert message["produced_at"] == "2026-11-13T10:00:10.020Z"
        assert message["payload"]["event_time"].endswith("00Z")
        assert isinstance(message["payload"]["details"]["price"], str)


class FakeRecord:
    def __init__(self, value: bytes | None, offset: int, key: str = "EURUSD:M1") -> None:
        self._value = value
        self._offset = offset

    def topic(self) -> str | None:
        return "market.candles.v1"

    def partition(self) -> int | None:
        return 0

    def offset(self) -> int | None:
        return self._offset

    def value(self) -> bytes | str | None:
        return self._value

    def error(self) -> None:
        return None


class FakeConsumer:
    def __init__(self, records: list[FakeRecord]) -> None:
        self._records = deque(records)
        self.commits: list[int] = []
        self.assigned: list[TopicPartition] = []
        self.closed = False
        self._on_assign: Callable[..., None] | None = None

    def subscribe(self, topics: list[str], on_assign: Callable[..., None]) -> None:
        self._on_assign = on_assign

    def trigger_assignment(self) -> None:
        assert self._on_assign is not None
        self._on_assign(self, [TopicPartition("market.candles.v1", 0)])

    def assign(self, partitions: list[TopicPartition]) -> None:
        self.assigned = partitions

    def get_watermark_offsets(self, partition: TopicPartition, timeout: float) -> tuple[int, int] | None:
        return (0, 42)

    def poll(self, timeout: float) -> KafkaRecord | None:
        return self._records.popleft() if self._records else None

    def commit(self, *, offsets: list[TopicPartition], asynchronous: bool) -> object:
        self.commits.append(offsets[0].offset)
        return None

    def close(self) -> None:
        self.closed = True


def message_bytes(type_: str, sequence: int, instrument: str = "EURUSD") -> bytes:
    message = copy.deepcopy(CLOSED_EXAMPLE)
    message["type"] = type_
    message["payload"].update(sequence=sequence, is_closed=type_ == "candle.closed", instrument=instrument)
    return json.dumps(message).encode()


def source_for(records: list[FakeRecord]) -> tuple[KafkaLiveCandleSource, FakeConsumer]:
    consumer = FakeConsumer(records)
    source = KafkaLiveCandleSource(
        consumer, "market.candles.v1", "EURUSD", "M1", CandleMessageDecoder(), logging.getLogger("test")
    )
    return source, consumer


def test_source_starts_at_the_end_of_the_log_and_reports_assignment() -> None:
    source, consumer = source_for([])
    assert source.has_partition_assignment() is False

    consumer.trigger_assignment()

    assert source.has_partition_assignment() is True
    assert consumer.assigned[0].offset == 42


def test_source_drops_updated_duplicates_out_of_order_and_other_streams() -> None:
    records = [
        FakeRecord(message_bytes("candle.updated", 1), 0),
        FakeRecord(message_bytes("candle.closed", 2), 1),
        FakeRecord(message_bytes("candle.closed", 2), 2),
        FakeRecord(message_bytes("candle.closed", 1), 3),
        FakeRecord(message_bytes("candle.closed", 3, "GBPUSD"), 4),
        FakeRecord(message_bytes("candle.closed", 4), 5),
    ]
    source, consumer = source_for(records)

    delivered = [source.poll(0.0) for _ in records]

    assert [c.sequence if c else None for c in delivered] == [None, 2, None, None, None, 4]


def test_source_commits_after_processing_the_candle() -> None:
    source, consumer = source_for([FakeRecord(message_bytes("candle.closed", 2), 7)])

    assert source.poll(0.0) is not None
    assert consumer.commits == []
    source.acknowledge()

    assert consumer.commits == [8]


def test_malformed_message_is_logged_with_topic_partition_offset_and_skipped(
    caplog: pytest.LogCaptureFixture,
) -> None:
    source, consumer = source_for(
        [FakeRecord(b"garbage", 9), FakeRecord(message_bytes("candle.closed", 2), 10)]
    )

    with caplog.at_level(logging.ERROR):
        first, second = source.poll(0.0), source.poll(0.0)

    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    fields = vars(errors[0])
    assert (fields["topic"], fields["partition"], fields["offset"]) == ("market.candles.v1", 0, 9)
    assert first is None and second is not None
    assert consumer.commits == [10]


def test_source_close_closes_the_consumer() -> None:
    source, consumer = source_for([])

    source.close()

    assert consumer.closed


class FakeProducer:
    def __init__(self, error: object = None, undelivered: int = 0) -> None:
        self.sent: list[tuple[str, bytes, bytes]] = []
        self._error = error
        self._undelivered = undelivered

    def produce(self, topic: str, value: bytes, key: bytes, on_delivery: Callable[..., None]) -> None:
        self.sent.append((topic, key, value))
        on_delivery(self._error, None)

    def flush(self, timeout: float) -> int:
        return self._undelivered


def publisher_for(producer: FakeProducer) -> KafkaEventPublisher:
    return KafkaEventPublisher(producer, "strategy.events.v1", StrategyEventEncoder(), FixedClock(), 1.0)


def test_publisher_sends_valid_message_keyed_by_run_id() -> None:
    producer = FakeProducer()

    publisher_for(producer).publish(marker_event()[0])  # type: ignore[arg-type]

    topic, key, value = producer.sent[0]
    assert (topic, key) == ("strategy.events.v1", str(RUN_ID).encode())
    assert SCHEMAS.errors(EVENT_SCHEMA, json.loads(value)) == []


@pytest.mark.parametrize("producer", [FakeProducer(error="broker down"), FakeProducer(undelivered=1)])
def test_publisher_raises_when_event_is_not_acknowledged(producer: FakeProducer) -> None:
    with pytest.raises(EventPublishError):
        publisher_for(producer).publish(marker_event()[0])  # type: ignore[arg-type]


def test_log_line_has_required_fields() -> None:
    record = logging.LogRecord("x", logging.ERROR, __file__, 1, "boom %s", ("now",), None)
    record.run_id = "r1"

    line = json.loads(JsonLineFormatter("strategy-execution").format(record))

    assert line["level"] == "error" and line["service"] == "strategy-execution"
    assert line["message"] == "boom now" and line["run_id"] == "r1" and "timestamp" in line


def test_log_line_carries_command_and_status_fields() -> None:
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "m", (), None)
    record.command_type, record.state, record.reason = "run.stop", "stopped", "user_request"

    line = json.loads(JsonLineFormatter("strategy-execution").format(record))

    assert (line["command_type"], line["state"], line["reason"]) == ("run.stop", "stopped", "user_request")


class StubReadiness(ReadinessCheck):
    def __init__(self) -> None:
        self.ready = False

    def is_ready(self) -> bool:
        return self.ready


class RecordingHttpMetrics(HttpMetrics):
    def __init__(self) -> None:
        self.requests: list[tuple[str, str, int]] = []

    def request_served(self, method: str, route: str, status: int, duration_s: float) -> None:
        self.requests.append((method, route, status))


def get(server: HealthServer, path: str) -> tuple[int, bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=3)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def test_health_server_serves_live_ready_and_metrics() -> None:
    readiness, http_metrics = StubReadiness(), RecordingHttpMetrics()
    server = HealthServer(0, readiness, lambda: b"metrics-text", http_metrics, host="127.0.0.1")
    server.start()
    try:
        results = [get(server, path) for path in ("/health/live", "/health/ready", "/other")]
        readiness.ready = True
        results.append(get(server, "/health/ready"))
        results.append(get(server, "/metrics"))
    finally:
        server.stop()

    assert [status for status, _ in results] == [200, 503, 404, 200, 200]
    assert results[-1][1] == b"metrics-text"
    assert http_metrics.requests == [
        ("GET", "/health/live", 200),
        ("GET", "/health/ready", 503),
        ("GET", "unmatched", 404),
        ("GET", "/health/ready", 200),
        ("GET", "/metrics", 200),
    ]
