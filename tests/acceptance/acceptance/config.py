"""Settings of an acceptance run, taken from the environment of the test container."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

MS_PER_S = 1000.0


@dataclass(frozen=True)
class Settings:
    """Endpoints and directories the checks use."""

    web_url: str
    gateway_url: str
    market_data_url: str
    strategy_execution_url: str
    kafka_bootstrap: str
    candle_interval_ms: int
    run_dir: Path
    contracts_dir: Path
    deploy_defaults_file: Path
    grafana_url: str
    prometheus_url: str
    rabbitmq_management_url: str
    rabbitmq_amqp_host: str
    account_dir: Path
    secrets_dir: Path
    fixture_dir: Path

    @classmethod
    def from_environment(cls) -> Settings:
        """Read the settings; a missing variable is an error of the test setup."""
        env = os.environ
        return cls(
            web_url=env["WEB_URL"],
            gateway_url=env["GATEWAY_URL"],
            market_data_url=env["MARKET_DATA_URL"],
            strategy_execution_url=env["STRATEGY_EXECUTION_URL"],
            kafka_bootstrap=env["KAFKA_BOOTSTRAP"],
            candle_interval_ms=int(env["GENERATOR_CANDLE_INTERVAL_MS"]),
            run_dir=Path(env["ACCEPTANCE_RUN_DIR"]),
            contracts_dir=Path(env["CONTRACTS_DIR"]),
            deploy_defaults_file=Path(env["DEPLOY_DEFAULTS_FILE"]),
            grafana_url=env.get("GRAFANA_URL", ""),
            prometheus_url=env.get("PROMETHEUS_URL", ""),
            rabbitmq_management_url=env.get("RABBITMQ_MANAGEMENT_URL", ""),
            rabbitmq_amqp_host=env.get("RABBITMQ_AMQP_HOST", ""),
            account_dir=Path(env["ACCOUNT_DIR"]),
            secrets_dir=Path(env["SECRETS_DIR"]),
            fixture_dir=Path(env.get("FIXTURE_DIR", "/fixtures")),
        )

    @property
    def stack_env_file(self) -> Path:
        """The configuration of the stack as the orchestrator last applied it (KEY=VALUE lines)."""
        return self.run_dir / "stack.env"

    @property
    def candle_interval_s(self) -> float:
        """T of docs/acceptance.md in seconds."""
        return self.candle_interval_ms / MS_PER_S

    @property
    def facts_dir(self) -> Path:
        """Facts collected on the host by run.sh."""
        return self.run_dir / "facts"

    @property
    def data_dir(self) -> Path:
        """Observations written by stages and by the validation ledger."""
        return self.run_dir / "data"

    @property
    def websocket_url(self) -> str:
        """The WebSocket endpoint as the browser reaches it, through web."""
        return self.web_url.replace("http", "ws", 1) + "/ws"


class DeployDefaults:
    """Default configuration values of the stack, read from deploy/.env.example."""

    def __init__(self, path: Path) -> None:
        """Parse KEY=VALUE lines; comments and blank lines are ignored."""
        self._values: dict[str, str] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            self._values[key.strip()] = value.strip()

    def value(self, name: str) -> str:
        """Return the default of a variable; unknown names are an error."""
        return self._values[name]
