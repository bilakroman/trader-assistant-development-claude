"""The strategies built into the service."""

from __future__ import annotations

from collections.abc import Mapping

from application.strategy_catalog import StrategyCatalog
from domain import demo_buy, demo_h1_direction, demo_message, demo_sell, every_fifth_candle
from domain.demo_buy import DemoBuy
from domain.demo_h1_direction import DemoH1Direction
from domain.demo_message import DemoMessage
from domain.demo_sell import DemoSell
from domain.every_fifth_candle import DEFAULT_INTERVAL, EveryFifthCandle
from domain.market_structure import strategy as market_structure
from domain.market_structure.run_settings import RunSettings
from domain.market_structure.strategy import MarketStructureStrategy
from domain.strategy import Strategy


class BuiltInStrategies:
    """Builds the catalog of built-in strategies; a new strategy is one class and one line here."""

    def __init__(self, market_structure_settings: RunSettings | None = None) -> None:
        """Receive the settings of `market-structure` (MS-21, MS-33, MS-35); None = the defaults."""
        self._market_structure = market_structure_settings or RunSettings()

    def catalog(self) -> StrategyCatalog:
        """Return the catalog."""
        return StrategyCatalog(
            {
                every_fifth_candle.STRATEGY_ID: self._every_fifth_candle,
                demo_buy.STRATEGY_ID: lambda parameters: DemoBuy(),
                demo_sell.STRATEGY_ID: lambda parameters: DemoSell(),
                demo_message.STRATEGY_ID: lambda parameters: DemoMessage(),
                demo_h1_direction.STRATEGY_ID: lambda parameters: DemoH1Direction(),
                market_structure.STRATEGY_ID: lambda parameters: MarketStructureStrategy(
                    self._market_structure
                ),
            }
        )

    @staticmethod
    def _every_fifth_candle(parameters: Mapping[str, str]) -> Strategy:
        return EveryFifthCandle(n=int(parameters.get("n", DEFAULT_INTERVAL)))
