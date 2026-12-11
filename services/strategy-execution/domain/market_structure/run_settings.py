"""Settings of the run of the market structure module (MS-21, MS-33, MS-35)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

from domain.market_structure.errors import InvalidRunSettingsError
from domain.market_structure.threshold import AtrSettings
from domain.timeframe import Timeframe

DEFAULT_DEADLINE_NUMERATOR = 2
DEFAULT_DEADLINE_DENOMINATOR = 3


@dataclass(frozen=True)
class DeadlineFraction:
    """The part of the interval between versions after which a missing version is due (MS-33: 2/3)."""

    numerator: int = DEFAULT_DEADLINE_NUMERATOR
    denominator: int = DEFAULT_DEADLINE_DENOMINATOR

    def __post_init__(self) -> None:
        """Accept a fraction in (0, 1] only."""
        if self.denominator < 1 or self.numerator < 1 or self.numerator > self.denominator:
            raise InvalidRunSettingsError(
                f"the deadline fraction must lie in (0, 1], got {self.numerator}/{self.denominator}"
            )

    def of(self, interval: timedelta) -> timedelta:
        """Return this part of `interval`."""
        return interval * self.numerator / self.denominator


@dataclass(frozen=True)
class RunSettings:
    """ATR settings per marked timeframe, the deadline fraction and the switch of the late versions."""

    h1: AtrSettings = field(default_factory=AtrSettings)
    m5: AtrSettings = field(default_factory=AtrSettings)
    m3: AtrSettings = field(default_factory=AtrSettings)
    deadline: DeadlineFraction = field(default_factory=DeadlineFraction)
    late_versions: bool = True

    def atr(self, timeframe: Timeframe) -> AtrSettings:
        """Return the ATR settings of a marked timeframe."""
        by_timeframe = {Timeframe.H1: self.h1, Timeframe.M5: self.m5, Timeframe.M3: self.m3}
        if timeframe not in by_timeframe:
            raise InvalidRunSettingsError(f"{timeframe} is not marked; the marked timeframes are H1, M5, M3")
        return by_timeframe[timeframe]
