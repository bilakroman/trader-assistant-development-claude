"""Configuration from environment variables (docs/design.md, "Configuration")."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

SERVICE_NAME = "strategy-execution"
CANDLES_TOPIC = "market.candles.v1"
EVENTS_TOPIC = "strategy.events.v1"
HEALTH_PORT = 8080
VALID_LOG_LEVELS = ("debug", "info", "warn", "error")


class ConfigurationError(Exception):
    """An environment variable holds an unusable value."""


@dataclass(frozen=True)
class Settings:
    """Validated settings of the service."""

    kafka_bootstrap: str
    log_level: str
    strategy_id: str
    instrument: str
    timeframe: str

    @classmethod
    def from_environment(cls, environment: Mapping[str, str]) -> Settings:
        """Read the variables, applying the documented defaults; fail fast on a bad value."""
        settings = cls(
            kafka_bootstrap=environment.get("KAFKA_BOOTSTRAP", "kafka:9092"),
            log_level=environment.get("LOG_LEVEL", "info").lower(),
            strategy_id=environment.get("STRATEGY_ID", "every-fifth-candle"),
            instrument=environment.get("STRATEGY_INSTRUMENT", "EURUSD"),
            timeframe=environment.get("STRATEGY_TIMEFRAME", "M1"),
        )
        if settings.log_level not in VALID_LOG_LEVELS:
            raise ConfigurationError(f"LOG_LEVEL must be one of {VALID_LOG_LEVELS}")
        return settings
