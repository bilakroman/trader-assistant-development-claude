"""Fixtures of the strategy-execution set: strategy-management on RabbitMQ, market-data on Kafka and as a
stub."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from acceptance.account import SecretFiles
from acceptance.candlefeed import CandleFeed
from acceptance.contracts import ContractValidator
from acceptance.executorset import ManagementPlayer, MarketPlayer, RunEventStream
from acceptance.hostfacts import HostFacts
from acceptance.kafka import KafkaCredentials, KafkaPublisher, TopicTap
from acceptance.oracle import AGGREGATED_WITH_M3, CsvFixture, StreamOracle
from acceptance.polling_http import HealthProbe
from acceptance.setconfig import SetSettings
from acceptance.stubclient import StubClient

INSTRUMENT = "EURUSD"
FIXTURE = "EURUSD_M1_utc.csv"
RABBITMQ_HOST = "rabbitmq"
RABBITMQ_MANAGEMENT_URL = "http://rabbitmq:15672"
EXECUTOR_READY_URL = "http://strategy-execution:8080/health/ready"
EVENTS_TOPIC = "strategy.events.v1"
MARKET_DATA_ACCOUNT = "market-data"
MARKET_DATA_SECRET = "kafka_market_data_password"
MANAGEMENT_SECRET = "rabbitmq_strategy_management_password"


@pytest.fixture(scope="session")
def management(secret_files: SecretFiles, validator: ContractValidator) -> Iterator[ManagementPlayer]:
    """Run commands and executor statuses, as strategy-management."""
    player = ManagementPlayer(RABBITMQ_HOST, secret_files.read(MANAGEMENT_SECRET), validator)
    yield player
    player.close()


@pytest.fixture(scope="session")
def events(set_settings: SetSettings, validator: ContractValidator) -> Iterator[RunEventStream]:
    """strategy.events.v1 from the start of the checks on."""
    tap = TopicTap(set_settings.kafka_bootstrap, EVENTS_TOPIC, from_beginning=False)
    tap.start()
    yield RunEventStream(tap, validator)
    tap.stop()


@pytest.fixture(scope="session")
def feed(set_settings: SetSettings, secret_files: SecretFiles, validator: ContractValidator) -> CandleFeed:
    """The oracle's stream of the EURUSD fixture with M3, as market-data publishes it (the run of the strategy
    `market-structure` needs M3), published with the account of market-data."""
    credentials = KafkaCredentials(MARKET_DATA_ACCOUNT, secret_files.read(MARKET_DATA_SECRET))
    messages = StreamOracle(CsvFixture(set_settings.fixture_dir / FIXTURE).rows, AGGREGATED_WITH_M3).messages
    return CandleFeed(
        KafkaPublisher(set_settings.kafka_bootstrap, credentials), validator, INSTRUMENT, messages
    )


@pytest.fixture(scope="session")
def market(stubs: dict[str, StubClient], feed: CandleFeed) -> MarketPlayer:
    """The market-data stub (warm-up history) and the live stream, moved together."""
    return MarketPlayer(stubs["market-data"], feed, INSTRUMENT)


@pytest.fixture(scope="session")
def executor_ready() -> HealthProbe:
    """GET /health/ready of strategy-execution."""
    return HealthProbe(EXECUTOR_READY_URL)


@pytest.fixture(scope="session")
def host_facts(set_settings: SetSettings) -> HostFacts:
    """Facts the operations of sets/strategy-execution/ops.sh left on the host."""
    return HostFacts(set_settings.facts_dir)
