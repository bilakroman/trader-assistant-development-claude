"""Fixtures of the strategy-outcomes set: the executor's part on Kafka, the REST reader, the oracle."""

from __future__ import annotations

import pytest

from acceptance.account import SecretFiles
from acceptance.contracts import ContractValidator
from acceptance.eventfeed import ExecutorPlayer, StoredEventReader
from acceptance.kafka import KafkaCredentials, KafkaPublisher
from acceptance.oracle import CsvFixture, OracleMessage, StreamOracle
from acceptance.rest import GatewayApi
from acceptance.setconfig import SetSettings

OUTCOMES_URL = "http://strategy-outcomes:8080"
EXECUTOR_ACCOUNT = "strategy-execution"
EXECUTOR_SECRET = "kafka_strategy_execution_password"
PAGE_LIMIT = 7
FIXTURE = "EURUSD_M1_utc.csv"


@pytest.fixture(scope="session")
def executor(
    set_settings: SetSettings, secret_files: SecretFiles, validator: ContractValidator
) -> ExecutorPlayer:
    """Publishes events with the account of strategy-execution."""
    credentials = KafkaCredentials(EXECUTOR_ACCOUNT, secret_files.read(EXECUTOR_SECRET))
    return ExecutorPlayer(KafkaPublisher(set_settings.kafka_bootstrap, credentials), validator)


@pytest.fixture
def stored(validator: ContractValidator) -> StoredEventReader:
    """Stored events through the REST API of strategy-outcomes, in small pages (paging is exercised)."""
    return StoredEventReader(GatewayApi(OUTCOMES_URL, validator, "rest:strategy-outcomes"), PAGE_LIMIT)


@pytest.fixture(scope="session")
def oracle_messages(set_settings: SetSettings) -> list[OracleMessage]:
    """The oracle's stream of the EURUSD fixture."""
    return StreamOracle(CsvFixture(set_settings.fixture_dir / FIXTURE).rows).messages
