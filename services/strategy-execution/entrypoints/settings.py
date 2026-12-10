"""Configuration from environment variables (docs/design.md, "Configuration")."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from domain.market_structure.run_settings import RunSettings
from entrypoints.market_structure_settings import MarketStructureEnvironment, MarketStructureSettingsError

SERVICE_NAME = "strategy-execution"
CANDLES_TOPIC = "market.candles.v1"
EVENTS_TOPIC = "strategy.events.v1"
HEALTH_PORT = 8080
DEFAULT_RABBITMQ_HOST = "rabbitmq"
DEFAULT_RABBITMQ_PORT = 5672
DEFAULT_MAX_LIVE_RUNS = 1
DEFAULT_MARKET_DATA_URL = "http://market-data:8080"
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
    rabbitmq_host: str
    rabbitmq_port: int
    rabbitmq_username: str
    rabbitmq_password_file: str
    max_live_runs: int
    market_data_url: str
    market_structure: RunSettings = field(default_factory=RunSettings)

    @classmethod
    def from_environment(cls, environment: Mapping[str, str]) -> Settings:
        """Read the variables, applying the documented defaults; fail fast on a bad value."""
        host, port = cls._rabbitmq_endpoint(environment.get("RABBITMQ_URL_HOST", DEFAULT_RABBITMQ_HOST))
        settings = cls(
            kafka_bootstrap=environment.get("KAFKA_BOOTSTRAP", "kafka:9092"),
            kafka_username=environment.get("KAFKA_USERNAME", ""),
            kafka_password_file=environment.get("KAFKA_PASSWORD_FILE", ""),
            log_level=environment.get("LOG_LEVEL", "info").lower(),
            rabbitmq_host=host,
            rabbitmq_port=port,
            rabbitmq_username=environment.get("RABBITMQ_USERNAME", ""),
            rabbitmq_password_file=environment.get("RABBITMQ_PASSWORD_FILE", ""),
            max_live_runs=cls._positive_integer(environment, "MAX_LIVE_RUNS", DEFAULT_MAX_LIVE_RUNS),
            market_data_url=environment.get("MARKET_DATA_URL", DEFAULT_MARKET_DATA_URL),
            market_structure=cls._market_structure(environment),
        )
        if settings.log_level not in VALID_LOG_LEVELS:
            raise ConfigurationError(f"LOG_LEVEL must be one of {VALID_LOG_LEVELS}")
        if bool(settings.kafka_username) != bool(settings.kafka_password_file):
            raise ConfigurationError("KAFKA_USERNAME and KAFKA_PASSWORD_FILE must be set together")
        if not settings.market_data_url.startswith("http://"):
            raise ConfigurationError("MARKET_DATA_URL must be an http:// URL")
        if not settings.rabbitmq_username or not settings.rabbitmq_password_file:
            raise ConfigurationError("RABBITMQ_USERNAME and RABBITMQ_PASSWORD_FILE are required")
        return settings

    def rabbitmq_password(self) -> str:
        """Read the AMQP password from its secret file."""
        password = Path(self.rabbitmq_password_file).read_text(encoding="utf-8").strip()
        if not password:
            raise ConfigurationError("RABBITMQ_PASSWORD_FILE is empty")
        return password

    @staticmethod
    def _market_structure(environment: Mapping[str, str]) -> RunSettings:
        try:
            return MarketStructureEnvironment(environment).settings()
        except MarketStructureSettingsError as error:
            raise ConfigurationError(str(error)) from error

    @staticmethod
    def _rabbitmq_endpoint(value: str) -> tuple[str, int]:
        host, separator, port = value.partition(":")
        if not host:
            raise ConfigurationError("RABBITMQ_URL_HOST must be a host name, optionally with :port")
        if not separator:
            return host, DEFAULT_RABBITMQ_PORT
        if not port.isdigit():
            raise ConfigurationError("RABBITMQ_URL_HOST has an invalid port")
        return host, int(port)

    @staticmethod
    def _positive_integer(environment: Mapping[str, str], name: str, default: int) -> int:
        raw = environment.get(name, str(default))
        if not raw.isdigit() or int(raw) < 1:
            raise ConfigurationError(f"{name} must be a positive integer")
        return int(raw)

    def kafka_client_config(self) -> dict[str, str | int | float | bool]:
        """Return the librdkafka properties of every client: brokers and, when set, SASL/SCRAM."""
        config: dict[str, str | int | float | bool] = {"bootstrap.servers": self.kafka_bootstrap}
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
