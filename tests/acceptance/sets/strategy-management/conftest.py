"""Fixtures of the strategy-management set: the executor on RabbitMQ, strategy.runs.v1, the REST API."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from acceptance.account import SecretFiles
from acceptance.contracts import ContractValidator
from acceptance.hostfacts import HostFacts
from acceptance.kafka import TopicTap
from acceptance.managementset import ExecutorRabbitPlayer, ManagementRuns, RunDriver, RunMessageStream
from acceptance.polling_http import HealthProbe
from acceptance.rest import GatewayApi
from acceptance.setconfig import SetSettings

INSTRUMENT = "EURUSD"
MANAGEMENT_URL = "http://strategy-management:8080"
MANAGEMENT_READY_URL = f"{MANAGEMENT_URL}/health/ready"
RABBITMQ_HOST = "rabbitmq"
EXECUTOR_SECRET = "rabbitmq_strategy_execution_password"
RUNS_TOPIC = "strategy.runs.v1"


@pytest.fixture(scope="session")
def executor(secret_files: SecretFiles, validator: ContractValidator) -> Iterator[ExecutorRabbitPlayer]:
    """Run commands and executor statuses, as strategy-execution."""
    player = ExecutorRabbitPlayer(RABBITMQ_HOST, secret_files.read(EXECUTOR_SECRET), validator)
    yield player
    player.close()


@pytest.fixture(scope="session")
def run_messages(set_settings: SetSettings, validator: ContractValidator) -> Iterator[RunMessageStream]:
    """strategy.runs.v1 from its beginning (the set's project is new: every message of the set's runs)."""
    tap = TopicTap(set_settings.kafka_bootstrap, RUNS_TOPIC, from_beginning=True)
    tap.start()
    yield RunMessageStream(tap, validator)
    tap.stop()


@pytest.fixture(scope="session")
def runs(validator: ContractValidator) -> ManagementRuns:
    """The REST API of strategy-management, called directly."""
    return ManagementRuns(GatewayApi(MANAGEMENT_URL, validator, "rest:strategy-management"))


@pytest.fixture(scope="session")
def driver(runs: ManagementRuns, executor: ExecutorRabbitPlayer) -> RunDriver:
    """Brings the set to a known run state."""
    return RunDriver(runs, executor, INSTRUMENT)


@pytest.fixture(scope="session")
def management_ready() -> HealthProbe:
    """GET /health/ready of strategy-management."""
    return HealthProbe(MANAGEMENT_READY_URL)


@pytest.fixture(scope="session")
def host_facts(set_settings: SetSettings) -> HostFacts:
    """Facts the operations of sets/strategy-management/ops.sh left on the host."""
    return HostFacts(set_settings.facts_dir)
