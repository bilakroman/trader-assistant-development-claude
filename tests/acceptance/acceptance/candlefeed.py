"""The strategy-execution set plays market-data on market.candles.v1: the oracle's stream of a fixture.

Rule 4 of "Service sets" (docs/design-i4.md): the candles are published straight to the topic, so the set does
not depend on the replay pace. The messages are those of the oracle (rule 6 of contracts/streams.md), the
envelope and the key those of the contract; `payload.sequence` strictly increases per key over everything the
feed publishes, also when the feed starts the data again (a rewind, rule 9), and is never below the position
the market-data stub gives the same candle in its history (so a live candle is never older than the warm-up by
sequence).
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from acceptance.contracts import ContractKind, ContractValidator
from acceptance.jsontypes import JsonObject
from acceptance.kafka import KafkaPublisher
from acceptance.oracle import M1, MAIN_TIMEFRAME, OracleMessage, format_utc

CANDLES_TOPIC = "market.candles.v1"
PRODUCER = "market-data"
SOURCE = "histdata"
SCHEMA_VERSION = 1
PRODUCED_AT_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
CLOSED_TYPE = "candle.closed"
UPDATED_TYPE = "candle.updated"


class CandleFeed:
    """Publishes the oracle's messages from a position; the position moves forward, or back for a rewind."""

    def __init__(
        self,
        publisher: KafkaPublisher,
        validator: ContractValidator,
        instrument: str,
        messages: Sequence[OracleMessage],
    ) -> None:
        """Publish messages of instrument through publisher; every message is validated first."""
        self._publisher = publisher
        self._validator = validator
        self._instrument = instrument
        self._messages = list(messages)
        self._stream_positions = self._positions_per_key(self._messages)
        self._last_sequence: dict[str, int] = {}
        self._position = 0

    @property
    def messages(self) -> list[OracleMessage]:
        """The oracle's messages the feed plays."""
        return list(self._messages)

    @property
    def position(self) -> int:
        """Index of the next message to publish."""
        return self._position

    @property
    def end(self) -> int:
        """The index after the last message (the end of the data, aggregates flushed)."""
        return len(self._messages)

    def seek(self, index: int) -> None:
        """Continue from the message at index, which must start an M1 group (or be the end of the data)."""
        if index != self.end and self._messages[index].candle.timeframe != M1:
            raise ValueError(f"message {index} does not start an M1 group")
        self._position = index

    def publish_until(self, index: int) -> int:
        """Publish the messages from the position up to index (exclusive); return how many were published."""
        if index < self._position:
            raise ValueError(f"cannot publish backwards from {self._position} to {index}")
        return self._publish(list(range(self._position, index)), index)

    def publish_closed_until(self, index: int, timeframes: frozenset[str]) -> int:
        """Like publish_until, but only the closed versions of the given timeframes (the keys of a run).

        Rule 1 of market.candles.v1 allows zero `candle.updated` messages; a run reads only its own keys.
        """
        if index < self._position:
            raise ValueError(f"cannot publish backwards from {self._position} to {index}")
        chosen = [
            position
            for position in range(self._position, index)
            if self._messages[position].closed and self._messages[position].candle.timeframe in timeframes
        ]
        return self._publish(chosen, index)

    def _publish(self, positions: list[int], index: int) -> int:
        items = [self._record(position) for position in positions]
        if items:
            self._publisher.publish_all(CANDLES_TOPIC, items)
        self._position = index
        return len(items)

    def boundary_after(self, moment: datetime) -> int:
        """Index of the first M1 message later than moment (the end of the data when there is none)."""
        for index, message in enumerate(self._messages):
            if message.candle.timeframe == M1 and message.candle.open_time > moment:
                return index
        return self.end

    def boundary_after_closed_main(self, start: int, count: int) -> int:
        """The M1 boundary right after the count-th closed main (M5) candle published from start."""
        seen = 0
        for index in range(start, self.end):
            message = self._messages[index]
            if message.closed and message.candle.timeframe == MAIN_TIMEFRAME:
                seen += 1
                if seen == count:
                    return self._next_boundary(index + 1)
        raise ValueError(f"the data has fewer than {count} closed {MAIN_TIMEFRAME} candles after {start}")

    def last_m1_before(self, index: int) -> datetime | None:
        """open_time of the last M1 candle before index (the replay cursor at that point), or None."""
        for position in range(index - 1, -1, -1):
            candle = self._messages[position].candle
            if candle.timeframe == M1:
                return candle.open_time
        return None

    def closed_main_times(self, start: int, end: int) -> list[str]:
        """open_time of every closed main (M5) candle among the messages start..end, in order."""
        return [
            format_utc(message.candle.open_time)
            for message in self._messages[start:end]
            if message.closed and message.candle.timeframe == MAIN_TIMEFRAME
        ]

    def _next_boundary(self, index: int) -> int:
        for position in range(index, self.end):
            if self._messages[position].candle.timeframe == M1:
                return position
        return self.end

    def _record(self, position: int) -> tuple[str, bytes]:
        message = self._messages[position]
        candle = message.candle
        key = f"{self._instrument}:{candle.timeframe}"
        sequence = max(self._last_sequence.get(key, 0) + 1, self._stream_positions[position])
        self._last_sequence[key] = sequence
        body: JsonObject = {
            "message_id": str(uuid.uuid4()),
            "type": CLOSED_TYPE if message.closed else UPDATED_TYPE,
            "schema_version": SCHEMA_VERSION,
            "produced_at": datetime.now(UTC).strftime(PRODUCED_AT_FORMAT),
            "producer": PRODUCER,
            "payload": {
                "instrument": self._instrument,
                "timeframe": candle.timeframe,
                "open_time": format_utc(candle.open_time),
                "open": format(candle.open, "f"),
                "high": format(candle.high, "f"),
                "low": format(candle.low, "f"),
                "close": format(candle.close, "f"),
                "is_closed": message.closed,
                "source": SOURCE,
                "sequence": sequence,
            },
        }
        self._validator.validate(ContractKind.CANDLE_MESSAGE, body, f"kafka-out:{CANDLES_TOPIC}")
        return key, json.dumps(body).encode("utf-8")

    @staticmethod
    def _positions_per_key(messages: Sequence[OracleMessage]) -> list[int]:
        """For each message, how many messages of its timeframe the stream has up to and including it."""
        counts: dict[str, int] = {}
        positions = []
        for message in messages:
            timeframe = message.candle.timeframe
            counts[timeframe] = counts.get(timeframe, 0) + 1
            positions.append(counts[timeframe])
        return positions
