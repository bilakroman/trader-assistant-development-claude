"""Validation and decoding of the candle object (`candle.schema.json`), as carried by Kafka and by REST.

Mirrors the authoritative schema by hand: the runtime image does not carry `/contracts`.
"""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal

from domain.candle import Candle
from domain.timeframe import Timeframe

REQUIRED_FIELDS = frozenset(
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
PAYLOAD_FIELDS = REQUIRED_FIELDS | {"volume"}
TIMEFRAMES = frozenset(timeframe.value for timeframe in Timeframe)
SOURCES = frozenset({"synthetic", "provider", "histdata"})
INSTRUMENT_PATTERN = re.compile(r"^[A-Z0-9]{3,12}$")
DECIMAL_PATTERN = re.compile(r"^-?[0-9]+(\.[0-9]+)?$")
TIMESTAMP_PATTERN = re.compile(r"Z$")
PRICE_FIELDS = ("open", "high", "low", "close")


class MalformedMessageError(Exception):
    """A message or object does not satisfy its contract."""


class CandlePayloadDecoder:
    """Turns a candle object into a `Candle` or rejects it."""

    def decode(self, payload: dict[str, object]) -> Candle:
        """Validate the object; raise `MalformedMessageError` with the reason otherwise."""
        fields = set(payload)
        if not fields >= REQUIRED_FIELDS or not fields <= PAYLOAD_FIELDS:
            raise MalformedMessageError(
                f"payload must have the fields {sorted(REQUIRED_FIELDS)} and optionally volume"
            )
        instrument = payload["instrument"]
        if not isinstance(instrument, str) or not INSTRUMENT_PATTERN.match(instrument):
            raise MalformedMessageError("instrument is invalid")
        timeframe = payload["timeframe"]
        if not isinstance(timeframe, str) or timeframe not in TIMEFRAMES:
            raise MalformedMessageError("timeframe is invalid")
        open_time = self.timestamp(payload["open_time"], "open_time")
        prices = {name: self._decimal(payload[name], name) for name in PRICE_FIELDS}
        closed = payload["is_closed"]
        if not isinstance(closed, bool):
            raise MalformedMessageError("is_closed must be a boolean")
        if payload["source"] not in SOURCES:
            raise MalformedMessageError("source is invalid")
        sequence = payload["sequence"]
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
            raise MalformedMessageError("sequence must be an integer of at least 1")
        volume = self._decimal(payload["volume"], "volume") if "volume" in payload else None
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
            volume=volume,
        )

    @staticmethod
    def timestamp(value: object, name: str) -> datetime:
        """Parse an RFC 3339 UTC timestamp."""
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
