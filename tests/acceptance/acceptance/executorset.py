"""The strategy-execution set plays the services around the executor (docs/design-i4.md, "Service sets").

- `ManagementPlayer`: strategy-management on RabbitMQ: run commands published to `run.commands` and executor
  statuses read from `strategy-management.status`, both with the account of strategy-management and validated
  against /contracts (commands.md).
- `MarketPlayer`: market-data: the replay position of the market-data stub (the warm-up history the executor
  reads over REST) and the live stream on `market.candles.v1` (CandleFeed), moved together.
- `RunEventStream`: the events the executor publishes on `strategy.events.v1`, validated, per run.
- `RunExpectation`: the oracle's events of a demo strategy for a run whose live data starts at a message.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import pika
from pika.adapters.blocking_connection import BlockingChannel
from pika.exceptions import AMQPError

from acceptance.candlefeed import CandleFeed
from acceptance.contracts import ContractKind, ContractValidator
from acceptance.i3runs import EventMatcher
from acceptance.jsontypes import JsonObject
from acceptance.kafka import TopicTap, ValidatedView
from acceptance.oracle import (
    EXTRA_TIMEFRAME,
    ExpectedEvent,
    StrategyOracle,
    closed_m5_indexes,
    format_utc,
)
from acceptance.polling import Poller
from acceptance.rabbit import (
    AMQP_PORT,
    AMQP_TIMEOUT_S,
    COMMANDS_EXCHANGE,
    COMMANDS_KEY,
    STATUS_QUEUE,
    VHOST,
    AmqpClient,
)
from acceptance.stubclient import StubClient

MANAGEMENT_ACCOUNT = "strategy-management"
ISSUED_AT_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
SCHEMA_VERSION = 1
LIVE_MODE = "live"
MAIN_TIMEFRAME = "M5"
STATUS_SOURCE = f"amqp:{STATUS_QUEUE}"
COMMAND_SOURCE = f"amqp-out:{COMMANDS_EXCHANGE}"
POLL_S = 0.2
SETTLE_S = 3.0
DECIMAL_PLACES = 5
REPLAY_RUNNING = "running"


@dataclass(frozen=True)
class ReceivedStatus:
    """One executor status message and when the check received it (monotonic seconds)."""

    body: JsonObject
    received_at: float

    @property
    def run_id(self) -> str:
        """The run the status is about (empty for executor.started)."""
        return str(self.body.get("run_id", ""))

    @property
    def state(self) -> str:
        """The reported state (empty for executor.started)."""
        return str(self.body.get("state", ""))

    @property
    def reason(self) -> str:
        """The reported reason, empty when none."""
        return str(self.body.get("reason", ""))

    @property
    def is_executor_started(self) -> bool:
        """Whether this is the executor.started announcement."""
        return str(self.body["type"]) == "executor.started"


class ManagementPlayer:
    """Sends run commands and reads executor statuses as strategy-management does."""

    def __init__(self, host: str, password: str, validator: ContractValidator) -> None:
        """Connect to the broker at host with the strategy-management account."""
        self._publisher = AmqpClient(host, MANAGEMENT_ACCOUNT, password)
        self._parameters = pika.ConnectionParameters(
            host=host,
            port=AMQP_PORT,
            virtual_host=VHOST,
            credentials=pika.PlainCredentials(MANAGEMENT_ACCOUNT, password),
            socket_timeout=AMQP_TIMEOUT_S,
            blocked_connection_timeout=AMQP_TIMEOUT_S,
        )
        self._validator = validator
        self._connection: pika.BlockingConnection | None = None
        self._channel: BlockingChannel | None = None
        self._statuses: list[ReceivedStatus] = []

    def start(self, run_id: str, strategy_id: str, instrument: str, timeframe: str = MAIN_TIMEFRAME) -> str:
        """Send run.start; return its command_id."""
        return self._send(
            {
                "type": "run.start",
                "run_id": run_id,
                "strategy_id": strategy_id,
                "instrument": instrument,
                "timeframe": timeframe,
                "mode": LIVE_MODE,
            }
        )

    def stop(self, run_id: str) -> str:
        """Send run.stop; return its command_id."""
        return self._send({"type": "run.stop", "run_id": run_id})

    def send_raw(self, payload: bytes) -> None:
        """Publish a body that is not a valid command (NC-I2-06), as strategy-management."""
        self._publisher.publish_raw(COMMANDS_EXCHANGE, COMMANDS_KEY, payload)

    def statuses(self) -> list[ReceivedStatus]:
        """Every status received so far, after taking what is waiting in the queue."""
        self._drain()
        return list(self._statuses)

    def wait_for_status(
        self, run_id: str, states: tuple[str, ...], timeout_s: float, since: float = 0.0
    ) -> ReceivedStatus:
        """The first status of run_id with one of states received after since (monotonic)."""
        return Poller(POLL_S).until(
            lambda: next(
                (
                    status
                    for status in self.statuses()
                    if status.run_id == run_id and status.state in states and status.received_at >= since
                ),
                None,
            ),
            timeout_s,
            f"a status {'/'.join(states)} of run {run_id}",
        )

    def wait_for_executor_started(self, since: float, timeout_s: float) -> ReceivedStatus:
        """The first executor.started received after since."""
        return Poller(POLL_S).until(
            lambda: next(
                (s for s in self.statuses() if s.is_executor_started and s.received_at >= since), None
            ),
            timeout_s,
            "executor.started",
        )

    def of_run(self, run_id: str) -> list[ReceivedStatus]:
        """The statuses of run_id received so far."""
        return [status for status in self.statuses() if status.run_id == run_id]

    def close(self) -> None:
        """Close the status connection."""
        self._disconnect()

    def _send(self, fields: JsonObject) -> str:
        command_id = str(uuid.uuid4())
        command: JsonObject = {
            "command_id": command_id,
            "schema_version": SCHEMA_VERSION,
            "issued_at": datetime.now(UTC).strftime(ISSUED_AT_FORMAT),
            "producer": MANAGEMENT_ACCOUNT,
            **fields,
        }
        self._validator.validate(ContractKind.RUN_COMMAND, command, COMMAND_SOURCE)
        self._publisher.publish_raw(COMMANDS_EXCHANGE, COMMANDS_KEY, json.dumps(command).encode("utf-8"))
        return command_id

    def _drain(self) -> None:
        """Take every waiting status; a broker that is away is no error (NC-I2-07): the next call retries."""
        try:
            channel = self._open_channel()
            while True:
                _method, _properties, body = channel.basic_get(queue=STATUS_QUEUE, auto_ack=True)
                if body is None:
                    return
                self._accept(body)
        except AMQPError:
            self._disconnect()

    def _accept(self, body: bytes) -> None:
        decoded = json.loads(body.decode("utf-8"))
        if not isinstance(decoded, dict):
            raise AssertionError(f"a status is not a JSON object: {body[:100]!r}")
        self._validator.validate(ContractKind.RUN_STATUS, decoded, STATUS_SOURCE)
        self._statuses.append(ReceivedStatus(decoded, time.monotonic()))

    def _open_channel(self) -> BlockingChannel:
        if self._channel is not None and self._channel.is_open:
            return self._channel
        self._disconnect()
        self._connection = pika.BlockingConnection(self._parameters)
        self._channel = self._connection.channel()
        return self._channel

    def _disconnect(self) -> None:
        connection, self._connection, self._channel = self._connection, None, None
        if connection is not None and connection.is_open:
            try:
                connection.close()
            except AMQPError:
                return


class RunEventStream:
    """The events on strategy.events.v1 since the set started, validated, by run."""

    def __init__(self, tap: TopicTap, validator: ContractValidator) -> None:
        """Read what tap collects; every message is validated against its schema."""
        self._view = ValidatedView(tap, ContractKind.STRATEGY_EVENT_MESSAGE, validator)

    def of(self, run_id: str) -> list[JsonObject]:
        """The event payloads of run_id in the order they were published."""
        return [message.payload for message in self._view.refresh() if message.payload["run_id"] == run_id]

    def count(self) -> int:
        """How many events of any run were published since the set started."""
        return len(self._view.refresh())

    def settled(self, run_id: str, count: int, timeout_s: float) -> list[JsonObject]:
        """Wait for at least count events of run_id (at most timeout_s), then until nothing more arrives.

        The events are returned also when fewer arrived in time: the check compares them, showing the gap.
        """
        deadline = time.monotonic() + timeout_s
        events = self.of(run_id)
        while len(events) < count and time.monotonic() < deadline:
            time.sleep(POLL_S)
            events = self.of(run_id)
        while True:
            time.sleep(SETTLE_S)
            again = self.of(run_id)
            if len(again) == len(events):
                return again
            events = again


class MarketPlayer:
    """The replay position of the market-data stub and the live candle stream, moved together."""

    def __init__(self, stub: StubClient, feed: CandleFeed, instrument: str) -> None:
        """Drive the stub of market-data and the feed of instrument."""
        self._stub = stub
        self._feed = feed
        self._instrument = instrument

    @property
    def feed(self) -> CandleFeed:
        """The live stream."""
        return self._feed

    def replay_from(self, index: int) -> None:
        """A replay (re)started whose next message is at index: the stub serves the history before it."""
        cursor = self._feed.last_m1_before(index)
        body: JsonObject = {"state": REPLAY_RUNNING}
        if cursor is not None:
            body["cursor_time"] = format_utc(cursor)
        self._stub.control("replay", self._instrument, body)
        self._feed.seek(index)

    def serve_only(self, timeframes: tuple[str, ...]) -> None:
        """market-data serves only these timeframes (MARKET_TIMEFRAMES)."""
        self._stub.control("timeframes", self._instrument, {"timeframes": list(timeframes)})

    def advance_to(self, index: int) -> None:
        """Publish the stream up to index and move the stub's cursor with it."""
        self._feed.publish_until(index)
        self._move_cursor(index)

    def advance_in_batches(self, index: int, batch: int, pause_s: float) -> None:
        """Like advance_to, in batches of `batch` messages with a pause after each (the runs read the stream
        slower than it is published; the pauses spread the load of the broker over the time they need)."""
        while self._feed.position < index:
            self.advance_to(min(self._feed.position + batch, index))
            if self._feed.position < index:
                time.sleep(pause_s)

    def _move_cursor(self, index: int) -> None:
        cursor = self._feed.last_m1_before(index)
        body: JsonObject = {"state": REPLAY_RUNNING}
        if cursor is not None:
            body["cursor_time"] = format_utc(cursor)
        self._stub.control("replay", self._instrument, body)


class RunExpectation:
    """The oracle's events of a demo strategy whose first live candle is the first closed M5 from a point."""

    def __init__(self, feed: CandleFeed, strategy_id: str) -> None:
        """Expectations on the messages of feed."""
        self._messages = feed.messages
        self._oracle = StrategyOracle(strategy_id, DECIMAL_PLACES)

    def first_live_index(self, start: int) -> int:
        """The first closed M5 message at or after start."""
        return next(index for index in closed_m5_indexes(self._messages) if index >= start)

    def events(self, start: int, end: int) -> list[ExpectedEvent]:
        """The events of a run that receives the messages start..end live and everything before as history."""
        return self._oracle.events(self._messages[:end], self.first_live_index(start))

    def first_live_time(self, start: int) -> datetime:
        """open_time of the first live M5 candle of a run whose live data starts at start."""
        return self._messages[self.first_live_index(start)].candle.open_time

    def h1_before(self, moment: datetime) -> datetime | None:
        """open_time of the latest H1 candle that was closed before the M5 candle at moment closed."""
        latest = None
        for message in self._messages:
            candle = message.candle
            if message.closed and candle.timeframe == EXTRA_TIMEFRAME:
                latest = candle.open_time
            if message.closed and candle.timeframe == MAIN_TIMEFRAME and candle.open_time == moment:
                return latest
        return None

    @staticmethod
    def published(events: list[JsonObject]) -> list[tuple[object, ...]]:
        """Published event payloads in the form of ExpectedEvent.as_tuple."""
        return [EventMatcher.stored_tuple(event) for event in events]


class ExecutorRun:
    """One run a check starts and stops through the management player."""

    def __init__(self, management: ManagementPlayer, strategy_id: str, instrument: str) -> None:
        """A new run id for strategy_id on instrument (main timeframe M5)."""
        self.run_id = str(uuid.uuid4())
        self._management = management
        self._strategy_id = strategy_id
        self._instrument = instrument
        self.sent_at = 0.0

    def start(self) -> None:
        """Send run.start."""
        self.sent_at = time.monotonic()
        self._management.start(self.run_id, self._strategy_id, self._instrument)

    def wait_running(self, timeout_s: float) -> ReceivedStatus:
        """The first answer to the start; it must be `running`."""
        answer = self._management.wait_for_status(
            self.run_id, ("running", "stopped", "failed"), timeout_s, self.sent_at
        )
        assert answer.state == "running", f"run {self.run_id} answered {answer.body}"
        return answer

    def start_running(self, timeout_s: float) -> ReceivedStatus:
        """Send run.start and wait for `running`."""
        self.start()
        return self.wait_running(timeout_s)

    def stop(self, timeout_s: float) -> ReceivedStatus:
        """Send run.stop and wait for the executor's `stopped` (or `failed`)."""
        since = time.monotonic()
        self._management.stop(self.run_id)
        return self._management.wait_for_status(self.run_id, ("stopped", "failed"), timeout_s, since)
