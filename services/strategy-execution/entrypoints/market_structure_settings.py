"""Settings of the strategy `market-structure` from environment variables (MS-21, MS-33, MS-35)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from domain.errors import DomainError
from domain.market_structure.run_settings import DeadlineFraction, RunSettings
from domain.market_structure.threshold import AtrSettings
from domain.timeframe import Timeframe

PREFIX = "MARKET_STRUCTURE_"
DEADLINE_VARIABLE = f"{PREFIX}DEADLINE_FRACTION"
LATE_VARIABLE = f"{PREFIX}LATE_VERSIONS"
DEFAULT_DEADLINE = "2/3"
DEFAULT_ATR_PERIOD = "14"
DEFAULT_ATR_MULTIPLIER = "1.5"
SWITCH_VALUES = {"on": True, "off": False}
FRACTION_PATTERN = re.compile(r"^([0-9]+)/([0-9]+)$")


class MarketStructureSettingsError(Exception):
    """A setting of `market-structure` holds an unusable value."""


class MarketStructureEnvironment:
    """Reads `MARKET_STRUCTURE_*`: ATR period and multiplier per timeframe, deadline fraction, late switch."""

    def __init__(self, environment: Mapping[str, str]) -> None:
        """Read from `environment`."""
        self._environment = environment

    def settings(self) -> RunSettings:
        """Return the validated settings; raise `MarketStructureSettingsError` on a bad value."""
        try:
            return RunSettings(
                h1=self._atr(Timeframe.H1),
                m5=self._atr(Timeframe.M5),
                m3=self._atr(Timeframe.M3),
                deadline=self._deadline(),
                late_versions=self._late_versions(),
            )
        except DomainError as error:
            raise MarketStructureSettingsError(str(error)) from error

    def _atr(self, timeframe: Timeframe) -> AtrSettings:
        period_name = f"{PREFIX}ATR_PERIOD_{timeframe.value}"
        multiplier_name = f"{PREFIX}ATR_MULTIPLIER_{timeframe.value}"
        period = self._environment.get(period_name, DEFAULT_ATR_PERIOD)
        if not period.isdigit():
            raise MarketStructureSettingsError(f"{period_name} must be a positive integer")
        try:
            multiplier = Decimal(self._environment.get(multiplier_name, DEFAULT_ATR_MULTIPLIER))
        except InvalidOperation as error:
            raise MarketStructureSettingsError(f"{multiplier_name} must be a decimal number") from error
        if not multiplier.is_finite():
            raise MarketStructureSettingsError(f"{multiplier_name} must be a decimal number")
        return AtrSettings(int(period), multiplier)

    def _deadline(self) -> DeadlineFraction:
        match = FRACTION_PATTERN.match(self._environment.get(DEADLINE_VARIABLE, DEFAULT_DEADLINE))
        if match is None:
            raise MarketStructureSettingsError(f"{DEADLINE_VARIABLE} must be a fraction such as 2/3")
        return DeadlineFraction(int(match.group(1)), int(match.group(2)))

    def _late_versions(self) -> bool:
        value = self._environment.get(LATE_VARIABLE, "on").lower()
        if value not in SWITCH_VALUES:
            raise MarketStructureSettingsError(f"{LATE_VARIABLE} must be on or off")
        return SWITCH_VALUES[value]
