"""Validation and decoding of `market.candles.v1` messages.

Mirrors contracts/schemas/candle-message.schema.json by hand: the runtime image does not carry
`/contracts`. Unit tests compare this class with the authoritative schemas.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import replace

from adapters.candle_payload_decoder import CandlePayloadDecoder, MalformedMessageError
from domain.candle import Candle

MESSAGE_FIELDS = frozenset({"message_id", "type", "schema_version", "produced_at", "producer", "payload"})
MESSAGE_TYPES = {"candle.updated": False, "candle.closed": True}
PRODUCER = "market-data"
SCHEMA_VERSION = 1

__all__ = ["CandleMessageDecoder", "MalformedMessageError"]


class CandleMessageDecoder:
    """Turns the bytes of a candle message into a `Candle` or rejects them."""

    def __init__(self) -> None:
        """Create the decoder of the candle object inside the message."""
        self._payload = CandlePayloadDecoder()

    def decode(self, raw: bytes) -> Candle:
        """Parse and validate; raise `MalformedMessageError` with the reason otherwise."""
        try:
            message = json.loads(raw)
        except ValueError as error:
            raise MalformedMessageError(f"not JSON: {error}") from error
        message = self._object(message, "message")
        self._exact_fields(message, MESSAGE_FIELDS, "message")
        self._uuid(message["message_id"], "message_id")
        if message["type"] not in MESSAGE_TYPES:
            raise MalformedMessageError("type is not a candle type")
        if message["schema_version"] != SCHEMA_VERSION or isinstance(message["schema_version"], bool):
            raise MalformedMessageError("schema_version must be 1")
        produced_at = self._payload.timestamp(message["produced_at"], "produced_at")
        if message["producer"] != PRODUCER:
            raise MalformedMessageError("producer must be market-data")
        candle = self._payload.decode(self._object(message["payload"], "payload"))
        if candle.is_closed is not MESSAGE_TYPES[message["type"]]:
            raise MalformedMessageError("is_closed does not match the message type")
        return replace(candle, produced_at=produced_at)

    @staticmethod
    def _object(value: object, name: str) -> dict[str, object]:
        if not isinstance(value, dict):
            raise MalformedMessageError(f"{name} must be an object")
        return value

    @staticmethod
    def _exact_fields(value: dict[str, object], expected: frozenset[str], name: str) -> None:
        if set(value) != expected:
            raise MalformedMessageError(f"{name} must have exactly the fields {sorted(expected)}")

    @staticmethod
    def _uuid(value: object, name: str) -> None:
        try:
            uuid.UUID(str(value))
        except ValueError as error:
            raise MalformedMessageError(f"{name} is not a UUID") from error
        if not isinstance(value, str):
            raise MalformedMessageError(f"{name} is not a UUID")
