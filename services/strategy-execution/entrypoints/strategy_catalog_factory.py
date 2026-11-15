"""The strategies built into the service."""

from __future__ import annotations

from collections.abc import Mapping

from application.strategy_catalog import StrategyCatalog
from domain.every_fifth_candle import DEFAULT_INTERVAL, EveryFifthCandle
from domain.strategy import Strategy

EVERY_FIFTH_CANDLE_ID = "every-fifth-candle"


class BuiltInStrategies:
    """Builds the catalog of built-in strategies."""

    def catalog(self) -> StrategyCatalog:
        """Return the catalog."""
        return StrategyCatalog({EVERY_FIFTH_CANDLE_ID: self._every_fifth_candle})

    @staticmethod
    def _every_fifth_candle(parameters: Mapping[str, str]) -> Strategy:
        return EveryFifthCandle(n=int(parameters.get("n", DEFAULT_INTERVAL)))
