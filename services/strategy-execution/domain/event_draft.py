"""What a strategy produces: an event without the identifiers the framework assigns."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum

from domain.errors import InvalidEventError

MAX_TEXT_LENGTH = 500
MARKER_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")


class EventType(Enum):
    """Types of strategy events known to contracts/schemas/strategy-event.schema.json."""

    BUY = "BUY"
    SELL = "SELL"
    MARKER = "MARKER"
    MESSAGE = "MESSAGE"


SIGNAL_TYPES = frozenset({EventType.BUY, EventType.SELL})


class MarkerAction(Enum):
    """What a `MARKER` event does to the marker named by its `marker_id` (streams.md, events rule 6)."""

    CREATE = "create"
    UPDATE = "update"
    HIDE = "hide"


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
    """Optional attributes of a candle-based event.

    `timeframe` is the timeframe to which the event relates, set by the strategy (rule 5). `marker_id` and
    `marker_action` come together or not at all (rule 6); an update or a hide names the `marker_id` of an
    earlier create of the same run.
    """

    instrument: str
    timeframe: str
    price: Decimal | None = None
    stop_loss: Decimal | None = None
    take_profit: Decimal | None = None
    marker_id: str | None = None
    marker_action: MarkerAction | None = None

    def __post_init__(self) -> None:
        """Reject a marker id without an action or the reverse, and an id the contract does not allow."""
        if (self.marker_id is None) != (self.marker_action is None):
            raise InvalidEventError("marker_id and marker_action come together")
        if self.marker_id is not None and MARKER_ID_PATTERN.fullmatch(self.marker_id) is None:
            raise InvalidEventError(
                f"marker_id {self.marker_id!r} does not match {MARKER_ID_PATTERN.pattern}"
            )

    def acts_on_a_marker(self) -> bool:
        """Tell whether the details create, update or hide a marker."""
        return self.marker_action is not None


@dataclass(frozen=True)
class EventDraft:
    """An event as a strategy sees it; `run_id`, `sequence` and `event_id` are assigned by the run.

    `event_time` is the `open_time` of the main-timeframe candle to which the event relates, possibly open
    (streams.md, `strategy.events.v1` rule 5).
    """

    type: EventType
    event_time: datetime
    content: EventContent
    details: EventDetails

    def __post_init__(self) -> None:
        """Reject a naive timestamp, a signal without a price and a marker action outside MARKER."""
        if self.event_time.tzinfo is None:
            raise InvalidEventError("event_time must be timezone-aware (UTC)")
        if self.type in SIGNAL_TYPES and self.details.price is None:
            raise InvalidEventError(f"a {self.type.value} event must carry details.price")
        if self.details.acts_on_a_marker() and self.type is not EventType.MARKER:
            raise InvalidEventError(f"a {self.type.value} event cannot carry a marker action")
