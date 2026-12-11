"""AC-I7-07, NC-I7-05: the five demo strategies on a recorded stream produce the events of `integration/i7`.

`tests/data/recorded_stream/candles.csv` is a stream of `market.candles.v1` messages in the order of the
topic (M1 with one `candle.updated` and its `candle.closed` per minute, after each M1 version the versions of
M5 and H1, some messages of another instrument), 2026-01-05 05:00 .. 09:00 UTC. A run starts at 06:00: the
warm-up reads the closed candles published before, the source delivers the messages from 06:00 on through
the Kafka adapter. `expected_events.json` holds the events the code of `integration/i7` (b08948b, before
contract set 1.4.0 was implemented) produced on this stream; the tests never regenerate it.
"""

from __future__ import annotations

import copy
import csv
import json
import logging
import uuid
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from confluent_kafka import TopicPartition

from adapters.candle_message_decoder import CandleMessageDecoder
from adapters.kafka_clients import KafkaRecord
from adapters.kafka_live_candle_source import KafkaLiveCandleSource
from application.candle_history import CandleHistory
from application.event_publisher import EventPublisher
from application.run_loop import RunLoop
from application.signals import ReadinessSignal, StopSignal
from application.warm_up import WarmUp
from domain.candle import Candle
from domain.run import Run, StrategyEvent
from domain.timeframe import Timeframe
from entrypoints.strategy_catalog_factory import BuiltInStrategies
from tests.fakes import RecordingMetrics, unused_time_range_runner
from tests.support import CONTRACTS_DIR

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "recorded_stream"
STREAM_FILE = DATA_DIR / "candles.csv"
EXPECTED_FILE = DATA_DIR / "expected_events.json"
TOPIC = "market.candles.v1"
INSTRUMENT = "EURUSD"
RUN_ID = uuid.UUID("9b2f6a2e-1c1d-4f53-8a0e-6f6a1d2c3b4a")
RUN_START = datetime(2026, 1, 5, 6, 0, tzinfo=UTC)
DEMO_STRATEGIES = ("every-fifth-candle", "demo-buy", "demo-sell", "demo-message", "demo-h1-direction")
DURATIONS = {
    "M1": timedelta(minutes=1),
    "M3": timedelta(minutes=3),
    "M5": timedelta(minutes=5),
    "H1": timedelta(hours=1),
}
TEMPLATE: dict[str, Any] = json.loads((CONTRACTS_DIR / "examples" / "candle-message.closed.json").read_text())


class StreamRecord:
    """One recorded message as the consumer client returns it."""

    def __init__(self, value: bytes, offset: int) -> None:
        self._value = value
        self._offset = offset

    def topic(self) -> str | None:
        return TOPIC

    def partition(self) -> int | None:
        return 0

    def offset(self) -> int | None:
        return self._offset

    def value(self) -> bytes | str | None:
        return self._value

    def error(self) -> None:
        return None


class ExhaustionStop(StopSignal):
    """Set by the consumer once the recording is played to its end."""

    def __init__(self) -> None:
        self.stopped = False

    def is_set(self) -> bool:
        return self.stopped


class RecordingConsumer:
    """A consumer client that plays the recorded messages; assigned at once, stops the run at the end."""

    def __init__(self, records: list[StreamRecord], stop: ExhaustionStop) -> None:
        self._records = deque(records)
        self._stop = stop

    def subscribe(self, topics: list[str], on_assign: Callable[..., None]) -> None:
        on_assign(self, [TopicPartition(TOPIC, 0)])

    def assign(self, partitions: list[TopicPartition]) -> None:
        return None

    def get_watermark_offsets(self, partition: TopicPartition, timeout: float) -> tuple[int, int] | None:
        return (0, 0)

    def poll(self, timeout: float) -> KafkaRecord | None:
        if not self._records:
            self._stop.stopped = True
            return None
        return self._records.popleft()

    def commit(self, *, offsets: list[TopicPartition], asynchronous: bool) -> object:
        return None

    def close(self) -> None:
        return None


class RecordedHistory(CandleHistory):
    """The closed candles of the recording that were complete at the start of the run."""

    def __init__(self, candles: list[Candle]) -> None:
        self._candles = candles

    def closed_candles(self, instrument: str, timeframe: Timeframe, limit: int) -> list[Candle]:
        matching = [
            c
            for c in self._candles
            if c.instrument == instrument and c.timeframe == timeframe.value and c.is_closed
        ]
        return matching[-limit:]


class ListPublisher(EventPublisher):
    def __init__(self) -> None:
        self.events: list[StrategyEvent] = []

    def publish(self, event: StrategyEvent) -> None:
        self.events.append(event)

    def close(self) -> None:
        return None


class NoReadiness(ReadinessSignal):
    def mark_ready(self) -> None:
        return None


class RecordedStream:
    """The recording split at the start of the run: history before it, messages from it on."""

    def __init__(self) -> None:
        with STREAM_FILE.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        start = next(
            i for i, row in enumerate(rows) if row["timeframe"] == "M1" and self._time(row) >= RUN_START
        )
        self._before = rows[:start]
        self._after = rows[start:]

    def history(self) -> RecordedHistory:
        decoder = CandleMessageDecoder()
        candles = [decoder.decode(self._message(row)) for row in self._before]
        return RecordedHistory([c for c in candles if c.open_time + DURATIONS[c.timeframe] <= RUN_START])

    def records(self) -> list[StreamRecord]:
        return [StreamRecord(self._message(row), offset) for offset, row in enumerate(self._after)]

    @staticmethod
    def _time(row: dict[str, str]) -> datetime:
        return datetime.fromisoformat(row["open_time"])

    @staticmethod
    def _message(row: dict[str, str]) -> bytes:
        message = copy.deepcopy(TEMPLATE)
        message["type"] = row["type"]
        message["payload"].update(
            instrument=row["instrument"],
            timeframe=row["timeframe"],
            open_time=row["open_time"],
            open=row["open"],
            high=row["high"],
            low=row["low"],
            close=row["close"],
            is_closed=row["type"] == "candle.closed",
            sequence=int(row["sequence"]),
        )
        return json.dumps(message).encode("utf-8")


class RecordedRun:
    """One run of a built-in strategy over the recording."""

    def __init__(self, strategy_id: str) -> None:
        self._strategy_id = strategy_id

    def events(self) -> list[dict[str, str | int | None]]:
        stream = RecordedStream()
        strategy = BuiltInStrategies().catalog().create(self._strategy_id, {})
        stop = ExhaustionStop()
        logger = logging.getLogger("recorded-stream")
        source = KafkaLiveCandleSource(
            RecordingConsumer(stream.records(), stop),
            TOPIC,
            INSTRUMENT,
            frozenset(tf.value for tf in (strategy.timeframe, *strategy.extra_timeframes)),
            strategy.delivery,
            CandleMessageDecoder(),
            logger,
        )
        publisher = ListPublisher()
        run = Run(RUN_ID, strategy.id, INSTRUMENT, strategy.timeframe.value, {})
        run.start()
        RunLoop(
            run,
            strategy,
            source,
            WarmUp(stream.history(), INSTRUMENT, unused_time_range_runner()),
            publisher,
            RecordingMetrics(),
            NoReadiness(),
            stop,
            logger,
        ).execute()
        return [self._summary(event) for event in publisher.events]

    @staticmethod
    def _summary(event: StrategyEvent) -> dict[str, str | int | None]:
        details = event.details
        return {
            "sequence": event.sequence,
            "type": event.type.value,
            "event_time": event.event_time.isoformat(),
            "timeframe": details.timeframe,
            "text": event.content.text,
            "price": None if details.price is None else str(details.price),
            "stop_loss": None if details.stop_loss is None else str(details.stop_loss),
            "take_profit": None if details.take_profit is None else str(details.take_profit),
        }


def test_the_recording_has_versions_of_every_declared_timeframe() -> None:
    types = {(row["timeframe"], row["type"]) for row in csv.DictReader(STREAM_FILE.open(encoding="utf-8"))}

    assert {("M5", "candle.updated"), ("H1", "candle.updated"), ("M1", "candle.updated")} <= types


@pytest.mark.parametrize("strategy_id", DEMO_STRATEGIES)
def test_a_demo_strategy_produces_the_recorded_events(strategy_id: str) -> None:
    expected = json.loads(EXPECTED_FILE.read_text(encoding="utf-8"))[strategy_id]

    events = RecordedRun(strategy_id).events()

    assert events == expected
    assert events, "the recording must make every demo strategy speak"
