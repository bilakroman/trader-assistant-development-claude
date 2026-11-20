"""The candle value object."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from domain.errors import InvalidCandleError


@dataclass(frozen=True)
class Candle:
    """One version of an OHLC candle; identity is (instrument, timeframe, open_time).

    Prices and the optional volume are `Decimal`, never binary floating point (contracts/README.md, rule 3).
    `timeframe` holds the contract code, for example `"M5"`; `Timeframe` compares equal to it.
    """

    instrument: str
    timeframe: str
    open_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    is_closed: bool
    sequence: int
    volume: Decimal | None = None

    def __post_init__(self) -> None:
        """Reject a candle that cannot exist."""
        if self.open_time.tzinfo is None:
            raise InvalidCandleError("open_time must be timezone-aware (UTC)")
        if self.sequence < 1:
            raise InvalidCandleError(f"sequence must be at least 1, got {self.sequence}")
