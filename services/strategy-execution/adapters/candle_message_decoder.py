"""Validation and decoding of `market.candles.v1` messages.

Mirrors contracts/schemas/candle-message.schema.json by hand: the runtime image does not carry
`/contracts`. Unit tests compare this class with the authoritative schemas.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from decimal import Decimal

from domain.candle import Candle

MESSAGE_FIELDS = frozenset({"message_id", "type", "schema_version", "produced_at", "producer", "payload"})
PAYLOAD_FIELDS = frozenset(
    {
        "instrument",
        "timeframe",
        "open_time",
        "open",
        "high",
        "low",
        "close",
        "is_closed",
        "source",
        "sequence",
    }
)
MESSAGE_TYPES = {"candle.updated": False, "candle.closed": True}
TIMEFRAMES = frozenset({"M1", "M5", "M15"})
SOURCES = frozenset({"synthetic", "provider"})
PRODUCER = "market-data"
SCHEMA_VERSION = 1
INSTRUMENT_PATTERN = re.compile(r"^[A-Z0-9]{3,12}$")
DECIMAL_PATTERN = re.compile(r"^-?[0-9]+(\.[0-9]+)?$")
TIMESTAMP_PATTERN = re.compile(r"Z$")
PRICE_FIELDS = ("open", "high", "low", "close")


class MalformedMessageError(Exception):
    """A message does not satisfy the candle message contract."""


class CandleMessageDecoder:
    """Turns the bytes of a candle message into a `Candle` or rejects them."""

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
        self._timestamp(message["produced_at"], "produced_at")
        if message["producer"] != PRODUCER:
            raise MalformedMessageError("producer must be market-data")
        payload = self._object(message["payload"], "payload")
        return self._candle(payload, MESSAGE_TYPES[message["type"]])

    def _candle(self, payload: dict[str, object], closed: bool) -> Candle:
        self._exact_fields(payload, PAYLOAD_FIELDS, "payload")
        instrument = payload["instrument"]
        if not isinstance(instrument, str) or not INSTRUMENT_PATTERN.match(instrument):
            raise MalformedMessageError("instrument is invalid")
        timeframe = payload["timeframe"]
        if not isinstance(timeframe, str) or timeframe not in TIMEFRAMES:
            raise MalformedMessageError("timeframe is invalid")
        open_time = self._timestamp(payload["open_time"], "open_time")
        prices = {name: self._decimal(payload[name], name) for name in PRICE_FIELDS}
        if payload["is_closed"] is not closed:
            raise MalformedMessageError("is_closed does not match the message type")
        if payload["source"] not in SOURCES:
            raise MalformedMessageError("source is invalid")
        sequence = payload["sequence"]
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
            raise MalformedMessageError("sequence must be an integer of at least 1")
        return Candle(
            instrument=instrument,
            timeframe=timeframe,
            open_time=open_time,
            open=prices["open"],
            high=prices["high"],
            low=prices["low"],
            close=prices["close"],
            is_closed=closed,
            sequence=sequence,
        )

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

    @staticmethod
    def _timestamp(value: object, name: str) -> datetime:
        if not isinstance(value, str) or not TIMESTAMP_PATTERN.search(value):
            raise MalformedMessageError(f"{name} must be an RFC 3339 UTC timestamp")
        try:
            return datetime.fromisoformat(value)
        except ValueError as error:
            raise MalformedMessageError(f"{name} is not a valid timestamp") from error

    @staticmethod
    def _decimal(value: object, name: str) -> Decimal:
        if not isinstance(value, str) or not DECIMAL_PATTERN.match(value):
            raise MalformedMessageError(f"{name} must be a decimal string")
        return Decimal(value)
