"""Encoding of strategy events as `strategy.events.v1` messages."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal

from domain.run import StrategyEvent

MESSAGE_TYPE = "strategy.event"
SCHEMA_VERSION = 1
PRODUCER = "strategy-execution"


class StrategyEventEncoder:
    """Builds the JSON value of a strategy event message (contracts/schemas/strategy-event-message)."""

    def encode(self, event: StrategyEvent, produced_at: datetime) -> bytes:
        """Return the UTF-8 JSON bytes."""
        message = {
            "message_id": str(event.event_id),
            "type": MESSAGE_TYPE,
            "schema_version": SCHEMA_VERSION,
            "produced_at": self._timestamp(produced_at, "milliseconds"),
            "producer": PRODUCER,
            "payload": {
                "event_id": str(event.event_id),
                "run_id": str(event.run_id),
                "strategy_id": event.strategy_id,
                "sequence": event.sequence,
                "event_time": self._timestamp(event.event_time, "auto"),
                "type": event.type.value,
                "content": {"text": event.content.text},
                "details": self._details(event),
            },
        }
        return json.dumps(message).encode("utf-8")

    def _details(self, event: StrategyEvent) -> dict[str, str]:
        details = {"instrument": event.details.instrument, "timeframe": event.details.timeframe}
        optional = {
            "price": event.details.price,
            "stop_loss": event.details.stop_loss,
            "take_profit": event.details.take_profit,
        }
        details.update({name: self._decimal(value) for name, value in optional.items() if value is not None})
        if event.details.marker_id is not None and event.details.marker_action is not None:
            details["marker_id"] = event.details.marker_id
            details["marker_action"] = event.details.marker_action.value
        presentation = {
            "marker_position": event.details.marker_position,
            "marker_group": event.details.marker_group,
            "marker_symbol": event.details.marker_symbol,
            "marker_text": event.details.marker_text,
            "marker_color": event.details.marker_color,
        }
        details.update({name: value for name, value in presentation.items() if value is not None})
        return details

    @staticmethod
    def _timestamp(value: datetime, precision: str) -> str:
        return value.astimezone(UTC).replace(tzinfo=None).isoformat(timespec=precision) + "Z"

    @staticmethod
    def _decimal(value: Decimal) -> str:
        return format(value, "f")
