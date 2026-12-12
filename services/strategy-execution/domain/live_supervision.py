"""The live supervision: a pure protocol between a strategy and its run for time and live history reads."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from domain.candle import Candle
from domain.event_draft import EventDraft
from domain.history_request import HistoryRequest
from domain.version_incident import VersionIncident


class LiveSupervision(ABC):
    """What a strategy needs besides the candles while it runs live (market-structure.md MS-32 .. MS-34).

    The strategy never reads a clock or the history itself:
    1. after every candle the run calls `requests` and serves each range through the history port, handing
       the closed candles (oldest first, possibly none) to `on_history`;
    2. when no candle arrived within a poll, the run calls `on_moment` with the current instant, so that a
       deadline can pass without a new candle; then it serves `requests` again.
    The drafts returned are published as the drafts of `on_candle`.
    After these calls the run takes the `version_incidents` to count and log them.
    """

    @abstractmethod
    def on_moment(self, moment: datetime) -> list[EventDraft]:
        """Take the current instant (UTC) while no candle arrives; return the drafts it releases."""

    @abstractmethod
    def requests(self) -> list[HistoryRequest]:
        """Return and forget the ranges the strategy needs read now."""

    @abstractmethod
    def on_history(self, request: HistoryRequest, candles: list[Candle]) -> list[EventDraft]:
        """Take the closed candles of one answered live request; return the drafts it releases."""

    @abstractmethod
    def version_incidents(self) -> list[VersionIncident]:
        """Return and forget the missed, late and recovered versions seen since the last call."""
