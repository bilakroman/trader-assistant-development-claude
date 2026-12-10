"""What a warm-up produced."""

from __future__ import annotations

from dataclasses import dataclass

from domain.event_draft import EventDraft


@dataclass(frozen=True)
class WarmUpOutcome:
    """The number of candles read and the drafts to publish before the first live candle (MS-26)."""

    candles: int
    drafts: tuple[EventDraft, ...]
