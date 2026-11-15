"""The strategy interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

from domain.candle import Candle
from domain.event_draft import EventDraft


class Strategy(ABC):
    """A pure decision rule: closed candles in, event drafts out.

    A strategy has no access to I/O, time or randomness other than through its arguments.
    """

    @abstractmethod
    def on_candle(self, candle: Candle) -> list[EventDraft]:
        """Handle one closed candle; called once per closed candle, in order."""
