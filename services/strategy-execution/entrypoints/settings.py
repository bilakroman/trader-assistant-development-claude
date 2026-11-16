"""Configuration from environment variables (docs/design.md, "Configuration")."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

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
    kafka_username: str
    kafka_password_file: str
    log_level: str
    strategy_id: str
    instrument: str
    timeframe: str

    @classmethod
    def from_environment(cls, environment: Mapping[str, str]) -> Settings:
        """Read the variables, applying the documented defaults; fail fast on a bad value."""
        settings = cls(
            kafka_bootstrap=environment.get("KAFKA_BOOTSTRAP", "kafka:9092"),
            kafka_username=environment.get("KAFKA_USERNAME", ""),
            kafka_password_file=environment.get("KAFKA_PASSWORD_FILE", ""),
            log_level=environment.get("LOG_LEVEL", "info").lower(),
            strategy_id=environment.get("STRATEGY_ID", "every-fifth-candle"),
            instrument=environment.get("STRATEGY_INSTRUMENT", "EURUSD"),
            timeframe=environment.get("STRATEGY_TIMEFRAME", "M1"),
        )
        if settings.log_level not in VALID_LOG_LEVELS:
            raise ConfigurationError(f"LOG_LEVEL must be one of {VALID_LOG_LEVELS}")
        if bool(settings.kafka_username) != bool(settings.kafka_password_file):
            raise ConfigurationError("KAFKA_USERNAME and KAFKA_PASSWORD_FILE must be set together")
        return settings

    def kafka_client_config(self) -> dict[str, str | bool]:
        """librdkafka properties shared by every client: brokers and, when configured, SASL/SCRAM-SHA-512."""
        config: dict[str, str | bool] = {"bootstrap.servers": self.kafka_bootstrap}
        if not self.kafka_username:
            return config
        password = Path(self.kafka_password_file).read_text(encoding="utf-8").strip()
        if not password:
            raise ConfigurationError("KAFKA_PASSWORD_FILE is empty")
        config.update(
            {
                "security.protocol": "SASL_PLAINTEXT",
                "sasl.mechanism": "SCRAM-SHA-512",
                "sasl.username": self.kafka_username,
                "sasl.password": password,
            }
        )
        return config
