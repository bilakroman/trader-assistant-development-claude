"""Unit tests of the adapters with fakes; schema checks use the authoritative /contracts."""

from __future__ import annotations

import copy
import http.client
import http.server
import json
import logging
import threading
import uuid
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from confluent_kafka import TopicPartition

from adapters.candle_list_reader import CandleListReader
from adapters.candle_message_decoder import CandleMessageDecoder, MalformedMessageError
from adapters.event_message_encoder import StrategyEventEncoder
from adapters.json_logging import JsonLineFormatter
from adapters.kafka_clients import KafkaRecord
from adapters.kafka_event_publisher import KafkaEventPublisher
from adapters.kafka_live_candle_source import KafkaLiveCandleSource
from adapters.market_data_history_client import MarketDataHistoryClient
from adapters.market_data_http import MarketDataHttp
from application.clock import Clock
from application.errors import EventPublishError, HistoryUnavailableError, TimeframeNotServedError
from application.http_metrics import HttpMetrics
from application.readiness import ReadinessCheck
from domain.candle_delivery import CandleDelivery
from domain.candle_windows import CandleWindows
from domain.errors import InvalidEventError
from domain.event_draft import EventContent, EventDetails, EventDraft, EventType, MarkerAction
from domain.every_fifth_candle import EveryFifthCandle
from domain.run import Run
from domain.strategy_context import StrategyContext
from domain.timeframe import Timeframe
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
    "bad-timeframe": lambda m: m["payload"].update(timeframe="H4"),
    "timeframe-m2-not-in-contract": lambda m: m["payload"].update(timeframe="M2"),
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


def test_decoder_accepts_an_m3_candle_like_the_schema() -> None:
    message = mutated(lambda m: m["payload"].update(timeframe="M3"))

    assert SCHEMAS.is_valid(CANDLE_SCHEMA, message) is True
    assert CandleMessageDecoder().decode(json.dumps(message).encode()).timeframe == Timeframe.M3


def test_timeframe_is_the_enum_of_common_schema_in_contract_order() -> None:
    schema = json.loads((CONTRACTS_DIR / "schemas" / "common.schema.json").read_text())

    assert [timeframe.value for timeframe in Timeframe] == schema["$defs"]["timeframe"]["enum"]


class FixedClock(Clock):
    def now(self) -> datetime:
        return datetime(2026, 11, 13, 10, 0, 10, 20000, tzinfo=UTC)


def marker_event(count: int = 1) -> list[object]:
    run = Run(RUN_ID, "every-fifth-candle", "EURUSD", "M1", {})
    run.start()
    strategy = EveryFifthCandle(n=1)
    context = StrategyContext(CandleWindows({Timeframe.M5: 1}))
    return [run.assign(strategy.on_candle(candle(i), context)[0]) for i in range(count)]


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


def message_bytes(type_: str, sequence: int, instrument: str = "EURUSD", timeframe: str = "M1") -> bytes:
    message = copy.deepcopy(CLOSED_EXAMPLE)
    message["type"] = type_
    message["payload"].update(
        sequence=sequence, is_closed=type_ == "candle.closed", instrument=instrument, timeframe=timeframe
    )
    return json.dumps(message).encode()


def source_for(records: list[FakeRecord]) -> tuple[KafkaLiveCandleSource, FakeConsumer]:
    consumer = FakeConsumer(records)
    source = KafkaLiveCandleSource(
        consumer,
        "market.candles.v1",
        "EURUSD",
        frozenset({"M1"}),
        CandleDelivery.CLOSED,
        CandleMessageDecoder(),
        logging.getLogger("test"),
    )
    return source, consumer


def test_source_starts_at_the_end_of_the_log_and_reports_assignment() -> None:
    source, consumer = source_for([])
    assert source.has_partition_assignment() is False

    consumer.trigger_assignment()

    assert source.has_partition_assignment() is True
    assert consumer.assigned[0].offset == 42


def test_source_drops_updated_versions_and_other_streams_and_leaves_duplicates_to_the_run() -> None:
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

    assert [c.sequence if c else None for c in delivered] == [None, 2, 2, 1, None, 4]


def test_source_of_an_m3_strategy_passes_its_m3_and_extra_keys_and_drops_the_others() -> None:
    timeframes = ("M1", "M3", "M5", "M15")
    records = [
        FakeRecord(message_bytes("candle.closed", i + 1, timeframe=tf), i) for i, tf in enumerate(timeframes)
    ]
    consumer = FakeConsumer(records)
    source = KafkaLiveCandleSource(
        consumer,
        "market.candles.v1",
        "EURUSD",
        frozenset({Timeframe.M3.value, Timeframe.M15.value}),
        CandleDelivery.CLOSED,
        CandleMessageDecoder(),
        logging.getLogger("test"),
    )

    delivered = [source.poll(0.0) for _ in records]

    assert [c.timeframe if c else None for c in delivered] == [None, "M3", None, "M15"]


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


def test_decoder_reads_the_optional_volume_as_decimal_and_its_absence_as_none() -> None:
    with_volume = json.loads((CONTRACTS_DIR / "examples" / "candle-message.closed.volume.json").read_text())

    assert CandleMessageDecoder().decode(json.dumps(with_volume).encode()).volume == Decimal(
        with_volume["payload"]["volume"]
    )
    assert CandleMessageDecoder().decode(json.dumps(CLOSED_EXAMPLE).encode()).volume is None


def test_decoder_accepts_h1_and_histdata() -> None:
    raw = (CONTRACTS_DIR / "examples" / "candle-message.closed.histdata-h1.json").read_bytes()

    decoded = CandleMessageDecoder().decode(raw)

    assert decoded.timeframe == "H1"


def test_source_passes_the_closed_candles_of_every_declared_timeframe_and_nothing_else() -> None:
    records = [
        FakeRecord(message_bytes("candle.closed", 2, timeframe="M5"), 0),
        FakeRecord(message_bytes("candle.closed", 3, timeframe="H1"), 1),
        FakeRecord(message_bytes("candle.closed", 4, timeframe="M1"), 2),
        FakeRecord(message_bytes("candle.updated", 5, timeframe="M5"), 3),
        FakeRecord(message_bytes("candle.closed", 6, instrument="GBPUSD", timeframe="M5"), 4),
    ]
    consumer = FakeConsumer(records)
    source = KafkaLiveCandleSource(
        consumer,
        "market.candles.v1",
        "EURUSD",
        frozenset({"M5", "H1"}),
        CandleDelivery.CLOSED,
        CandleMessageDecoder(),
        logging.getLogger("test"),
    )

    delivered = [source.poll(0.0) for _ in records]

    assert [(c.timeframe, c.sequence) if c else None for c in delivered] == [
        ("M5", 2),
        ("H1", 3),
        None,
        None,
        None,
    ]


def test_encoder_writes_stop_loss_and_take_profit_only_when_the_event_has_them() -> None:
    run = Run(RUN_ID, "demo-buy", "EURUSD", "M5", {})
    run.start()
    plain = run.assign(
        EventDraft(
            EventType.MESSAGE, candle(0).open_time, EventContent("hello"), EventDetails("EURUSD", "M5")
        )
    )
    signal = run.assign(
        EventDraft(
            EventType.BUY,
            candle(0).open_time,
            EventContent("BUY 1"),
            EventDetails(
                "EURUSD",
                "M5",
                Decimal("1.08050"),
                stop_loss=Decimal("1.07834"),
                take_profit=Decimal("1.08482"),
            ),
        )
    )

    plain_message = json.loads(StrategyEventEncoder().encode(plain, FixedClock().now()))
    signal_message = json.loads(StrategyEventEncoder().encode(signal, FixedClock().now()))

    assert SCHEMAS.errors(EVENT_SCHEMA, plain_message) == []
    assert SCHEMAS.errors(EVENT_SCHEMA, signal_message) == []
    assert plain_message["payload"]["details"] == {"instrument": "EURUSD", "timeframe": "M5"}
    assert signal_message["payload"]["details"] == {
        "instrument": "EURUSD",
        "timeframe": "M5",
        "price": "1.08050",
        "stop_loss": "1.07834",
        "take_profit": "1.08482",
    }


class StubMarketData:
    """A loopback HTTP server that answers `GET /api/v1/candles` with a scripted status and body."""

    def __init__(self, status: int, body: bytes) -> None:
        self.requests: list[tuple[str, str | None]] = []
        requests = self.requests

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                requests.append((self.path, self.headers.get("X-Correlation-Id")))
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:
                return

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def __enter__(self) -> StubMarketData:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(5)


def candle_items(*closed_flags: bool) -> bytes:
    items = []
    for index, closed in enumerate(closed_flags):
        payload = copy.deepcopy(CLOSED_EXAMPLE["payload"])
        payload.update(timeframe="M5", is_closed=closed, sequence=index + 1)
        items.append(payload)
    return json.dumps({"items": items}).encode()


def history_client(url: str) -> MarketDataHistoryClient:
    return MarketDataHistoryClient(CandleListReader(MarketDataHttp(url, "run-1", 2.0)))


def test_history_client_asks_for_the_newest_candles_and_keeps_the_closed_ones() -> None:
    with StubMarketData(200, candle_items(True, True, False)) as server:
        client = history_client(server.url)

        candles = client.closed_candles("EURUSD", Timeframe.M5, 3)

    assert [c.sequence for c in candles] == [1, 2]
    assert server.requests == [("/api/v1/candles?instrument=EURUSD&timeframe=M5&limit=3", "run-1")]


def test_history_client_answers_an_empty_list_for_an_empty_history() -> None:
    with StubMarketData(200, b'{"items": []}') as server:
        client = history_client(server.url)

        assert client.closed_candles("EURUSD", Timeframe.H1, 2) == []


def test_history_client_maps_404_to_timeframe_not_served() -> None:
    with StubMarketData(404, b'{"code": "NOT_FOUND"}') as server:
        client = history_client(server.url)

        with pytest.raises(TimeframeNotServedError):
            client.closed_candles("EURUSD", Timeframe.H1, 2)


@pytest.mark.parametrize(
    ("status", "body"),
    [(500, b"{}"), (200, b"not json"), (200, b'{"items": [{"instrument": "EURUSD"}]}'), (200, b"{}")],
)
def test_history_client_maps_every_other_failure_to_history_unavailable(status: int, body: bytes) -> None:
    with StubMarketData(status, body) as server:
        client = history_client(server.url)

        with pytest.raises(HistoryUnavailableError):
            client.closed_candles("EURUSD", Timeframe.M5, 2)


def test_history_client_reports_an_unreachable_market_data() -> None:
    with StubMarketData(200, b"{}") as server:
        url = server.url
    client = history_client(url)

    with pytest.raises(HistoryUnavailableError):
        client.closed_candles("EURUSD", Timeframe.M5, 2)


@pytest.mark.parametrize("url", ["https://market-data:8080", "market-data", "http://"])
def test_history_client_refuses_a_url_that_is_not_plain_http_with_a_host(url: str) -> None:
    with pytest.raises(ValueError, match="MARKET_DATA_URL"):
        MarketDataHttp(url, "run-1", 2.0)


def test_source_of_a_strategy_that_declares_versions_passes_them_in_topic_order() -> None:
    records = [
        FakeRecord(message_bytes("candle.updated", 1, timeframe="M1"), 0),
        FakeRecord(message_bytes("candle.updated", 2, timeframe="H1"), 1),
        FakeRecord(message_bytes("candle.closed", 3, timeframe="M1"), 2),
        FakeRecord(message_bytes("candle.updated", 4, timeframe="M15"), 3),
        FakeRecord(message_bytes("candle.updated", 5, instrument="GBPUSD", timeframe="M1"), 4),
    ]
    consumer = FakeConsumer(records)
    source = KafkaLiveCandleSource(
        consumer,
        "market.candles.v1",
        "EURUSD",
        frozenset({"M1", "H1"}),
        CandleDelivery.EVERY_VERSION,
        CandleMessageDecoder(),
        logging.getLogger("test"),
    )

    delivered = [source.poll(0.0) for _ in records]

    assert [(c.timeframe, c.sequence, c.is_closed) if c else None for c in delivered] == [
        ("M1", 1, False),
        ("H1", 2, False),
        ("M1", 3, True),
        None,
        None,
    ]


@pytest.mark.parametrize("action", list(MarkerAction))
def test_encoder_writes_the_marker_fields_and_the_message_satisfies_the_contract(
    action: MarkerAction,
) -> None:
    run = Run(RUN_ID, "version-probe", "EURUSD", "M1", {})
    run.start()
    event = run.assign(
        EventDraft(
            EventType.MARKER,
            candle(4).open_time,
            EventContent("H1 high"),
            EventDetails(
                "EURUSD",
                "H1",
                Decimal("1.08350"),
                marker_id="H1:level:20260105T0504:high",
                marker_action=action,
            ),
        )
    )

    message = json.loads(StrategyEventEncoder().encode(event, FixedClock().now()))

    assert SCHEMAS.errors(EVENT_SCHEMA, message) == []
    assert message["payload"]["event_time"] == "2026-01-05T05:04:00Z"
    assert message["payload"]["details"] == {
        "instrument": "EURUSD",
        "timeframe": "H1",
        "price": "1.08350",
        "marker_id": "H1:level:20260105T0504:high",
        "marker_action": action.value,
    }


def marker_message(action: MarkerAction, presentation: dict[str, str]) -> Message:
    run = Run(RUN_ID, "version-probe", "EURUSD", "M1", {})
    run.start()
    details = EventDetails(
        "EURUSD",
        "H1",
        marker_id="m1",
        marker_action=action,
        marker_position=presentation.get("marker_position"),
        marker_group=presentation.get("marker_group"),
        marker_symbol=presentation.get("marker_symbol"),
        marker_text=presentation.get("marker_text"),
        marker_color=presentation.get("marker_color"),
    )
    event = run.assign(EventDraft(EventType.MARKER, candle(4).open_time, EventContent("H1 high"), details))
    message: Message = json.loads(StrategyEventEncoder().encode(event, FixedClock().now()))
    return message


PRESENTATION = [
    ("marker_position", "above"),
    ("marker_position", "below"),
    ("marker_position", "center"),
    ("marker_position", ""),
    ("marker_group", "level.H1_1-a"),
    ("marker_group", "g" * 128),
    ("marker_group", ""),
    ("marker_symbol", "\u25b2" * 8),
    ("marker_symbol", ""),
    ("marker_text", "t" * 50),
    ("marker_text", ""),
    ("marker_color", "#0aF9b1"),
    ("marker_color", ""),
]


@pytest.mark.parametrize(("field", "value"), PRESENTATION)
def test_each_marker_presentation_field_is_sent_and_satisfies_the_contract(field: str, value: str) -> None:
    message = marker_message(MarkerAction.CREATE, {field: value})

    assert SCHEMAS.errors(EVENT_SCHEMA, message) == []
    assert message["payload"]["details"] == {
        "instrument": "EURUSD",
        "timeframe": "H1",
        "marker_id": "m1",
        "marker_action": "create",
        field: value,
    }


def test_an_update_carries_only_the_set_presentation_fields_an_empty_string_among_them() -> None:
    message = marker_message(MarkerAction.UPDATE, {"marker_symbol": "", "marker_color": "#FF0000"})

    assert SCHEMAS.errors(EVENT_SCHEMA, message) == []
    assert message["payload"]["details"] == {
        "instrument": "EURUSD",
        "timeframe": "H1",
        "marker_id": "m1",
        "marker_action": "update",
        "marker_symbol": "",
        "marker_color": "#FF0000",
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("marker_position", "left"),
        ("marker_group", "a..b"),
        ("marker_group", ".a"),
        ("marker_group", "a b"),
        ("marker_group", "g" * 129),
        ("marker_symbol", "s" * 9),
        ("marker_text", "t" * 51),
        ("marker_color", "#FFF"),
        ("marker_color", "red"),
        ("marker_color", "#FF0000\n"),
    ],
)
def test_an_invalid_marker_presentation_value_is_refused_by_domain_and_contract(
    field: str, value: str
) -> None:
    message = marker_message(MarkerAction.CREATE, {})
    message["payload"]["details"][field] = value

    with pytest.raises(InvalidEventError, match=field):
        marker_message(MarkerAction.CREATE, {field: value})
    if value != "#FF0000\n":
        assert SCHEMAS.errors(EVENT_SCHEMA, message) != []


def test_the_contract_and_the_domain_agree_that_a_marker_action_belongs_to_a_marker() -> None:
    message = json.loads(StrategyEventEncoder().encode(marker_event()[0], FixedClock().now()))  # type: ignore[arg-type]
    message["payload"]["type"] = "MESSAGE"
    message["payload"]["details"].update(marker_id="x", marker_action="create")

    assert SCHEMAS.errors(EVENT_SCHEMA, message) != []
    with pytest.raises(InvalidEventError):
        EventDraft(
            EventType.MESSAGE,
            candle(0).open_time,
            EventContent("x"),
            EventDetails("EURUSD", "M1", marker_id="x", marker_action=MarkerAction.CREATE),
        )
