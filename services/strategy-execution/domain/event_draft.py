"""What a strategy produces: an event without the identifiers the framework assigns."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum

from domain.errors import InvalidEventError

MAX_TEXT_LENGTH = 500


class EventType(Enum):
    """Types of strategy events known to contracts/schemas/strategy-event.schema.json."""

    BUY = "BUY"
    SELL = "SELL"
    MARKER = "MARKER"
    MESSAGE = "MESSAGE"


@dataclass(frozen=True)
class EventContent:
    """Human-readable part of an event."""

    text: str

    def __post_init__(self) -> None:
        """Reject text longer than the contract allows."""
        if len(self.text) > MAX_TEXT_LENGTH:
            raise InvalidEventError(f"text is longer than {MAX_TEXT_LENGTH} characters")


@dataclass(frozen=True)
class EventDetails:
    """Optional attributes of a candle-based event."""

    instrument: str
    timeframe: str
    price: Decimal


@dataclass(frozen=True)
class EventDraft:
    """An event as a strategy sees it; `run_id`, `sequence` and `event_id` are assigned by the run."""

    type: EventType
    event_time: datetime
    content: EventContent
    details: EventDetails

    def __post_init__(self) -> None:
        """Reject a naive timestamp: market time is always UTC."""
        if self.event_time.tzinfo is None:
            raise InvalidEventError("event_time must be timezone-aware (UTC)")
