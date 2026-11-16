"""The names of the secret files of docs/design.md, section "Secrets"."""

from __future__ import annotations

from dataclasses import dataclass

PROMETHEUS_PASSWORD_FILE = "prometheus_admin_password"
PROMETHEUS_WEB_FILE = "prometheus_web.yml"
APP_ACCOUNT_FILE = "app_account"
PROMETHEUS_ADMIN_USER = "admin"

_KAFKA_ACCOUNTS = (
    "admin",
    "market_data",
    "strategy_execution",
    "strategy_management",
    "strategy_outcomes",
    "gateway",
)
_RANDOM_SECRETS = (
    "session_signing_key",
    "postgres_admin_password",
    "db_market_data_password",
    "db_strategy_management_password",
    "db_strategy_outcomes_password",
    *(f"kafka_{account}_password" for account in _KAFKA_ACCOUNTS),
    "rabbitmq_admin_password",
    "rabbitmq_strategy_management_password",
    "rabbitmq_strategy_execution_password",
    "redis_admin_password",
    "redis_gateway_password",
    PROMETHEUS_PASSWORD_FILE,
    "kafka_ui_admin_password",
    "grafana_admin_password",
)


@dataclass(frozen=True)
class SecretCatalogue:
    """Names of the files that `make secrets` creates and that `make up` requires."""

    def random_secret_names(self) -> tuple[str, ...]:
        """Files holding a random value."""
        return _RANDOM_SECRETS

    def required_names(self) -> tuple[str, ...]:
        """Every file that must exist before the stack starts."""
        return (*_RANDOM_SECRETS, PROMETHEUS_WEB_FILE, APP_ACCOUNT_FILE)
