"""Catalog of the strategies a run can execute."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from application.errors import UnknownStrategyError
from domain.strategy import Strategy

StrategyFactory = Callable[[Mapping[str, str]], Strategy]


class StrategyCatalog:
    """Maps a strategy id to a factory that builds the strategy from run parameters."""

    def __init__(self, factories: Mapping[str, StrategyFactory]) -> None:
        """Create the catalog from its factories."""
        self._factories = dict(factories)

    def require(self, strategy_id: str) -> None:
        """Fail fast when the strategy is unknown."""
        if strategy_id not in self._factories:
            raise UnknownStrategyError(f"unknown strategy {strategy_id!r}")

    def create(self, strategy_id: str, parameters: Mapping[str, str]) -> Strategy:
        """Build a fresh strategy instance."""
        self.require(strategy_id)
        return self._factories[strategy_id](parameters)
