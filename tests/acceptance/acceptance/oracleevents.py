"""Strategy events of a run as strategy-execution would publish them, computed by the oracle from a fixture.

Used by the sets that play the executor (strategy-outcomes) and by the stubs that serve stored events. The
values come from the oracle (tests/acceptance/acceptance/oracle.py) and the identity rules of
contracts/streams.md (`strategy.events.v1`, rules 1 and 2); nothing comes from service code.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

from acceptance.jsontypes import JsonObject
from acceptance.oracle import (
    MAIN_TIMEFRAME,
    ExpectedEvent,
    OracleMessage,
    StrategyOracle,
    closed_m5_indexes,
    format_utc,
)

EVENT_MESSAGE_TYPE = "strategy.event"
EVENT_PRODUCER = "strategy-execution"
SCHEMA_VERSION = 1
FIXTURE_DECIMAL_PLACES = 5
PRODUCED_AT_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


class OracleRunEvents:
    """The events of one run of a demo strategy that starts at the first closed M5 candle of the stream."""

    def __init__(self, strategy_id: str, instrument: str, messages: Sequence[OracleMessage]) -> None:
        """Compute the expected events of strategy_id on the oracle's messages of instrument."""
        first_live = next(iter(closed_m5_indexes(messages)))
        self._strategy_id = strategy_id
        self._instrument = instrument
        self._expected = StrategyOracle(strategy_id, FIXTURE_DECIMAL_PLACES).events(messages, first_live)

    @property
    def expected(self) -> list[ExpectedEvent]:
        """The oracle's events in sequence order."""
        return list(self._expected)

    def payloads(self, run_id: str) -> list[JsonObject]:
        """The events as StrategyEvent payloads of run_id (strategy-event.schema.json)."""
        return [self._payload(run_id, event) for event in self._expected]

    def messages(self, run_id: str) -> list[JsonObject]:
        """The events as messages of strategy.events.v1 (strategy-event-message.schema.json)."""
        return [self.message_of(payload) for payload in self.payloads(run_id)]

    @staticmethod
    def message_of(payload: JsonObject) -> JsonObject:
        """The stream message that carries one event payload; message_id equals event_id."""
        return {
            "message_id": payload["event_id"],
            "type": EVENT_MESSAGE_TYPE,
            "schema_version": SCHEMA_VERSION,
            "produced_at": datetime.now(UTC).strftime(PRODUCED_AT_FORMAT),
            "producer": EVENT_PRODUCER,
            "payload": payload,
        }

    @staticmethod
    def event_id(run_id: str, sequence: int) -> str:
        """UUIDv5 with namespace run_id and name the decimal sequence (streams.md, rule 2)."""
        return str(uuid.uuid5(uuid.UUID(run_id), str(sequence)))

    def _payload(self, run_id: str, event: ExpectedEvent) -> JsonObject:
        details: JsonObject = {"instrument": self._instrument, "timeframe": MAIN_TIMEFRAME}
        for name, value in (
            ("price", event.price),
            ("stop_loss", event.stop_loss),
            ("take_profit", event.take_profit),
        ):
            if value is not None:
                details[name] = self._decimal_text(value)
        return {
            "event_id": self.event_id(run_id, event.sequence),
            "run_id": run_id,
            "strategy_id": self._strategy_id,
            "sequence": event.sequence,
            "event_time": format_utc(event.event_time),
            "type": event.type,
            "content": {"text": event.text},
            "details": details,
        }

    @staticmethod
    def _decimal_text(value: Decimal) -> str:
        return format(value, "f")
