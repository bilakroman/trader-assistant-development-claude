"""Fixtures of the gateway set: the gateway itself, the stubs behind it, the producers on Kafka, its log."""

from __future__ import annotations

import pytest

from acceptance.account import SecretFiles, ThrowawayAccount
from acceptance.bridge import HostBridge
from acceptance.candlefeed import CandleFeed
from acceptance.contracts import ContractValidator
from acceptance.eventfeed import ExecutorPlayer
from acceptance.gatewayset import GatewayLogReader, GatewayMetrics, RunPublisher
from acceptance.hostfacts import HostFacts
from acceptance.kafka import KafkaCredentials, KafkaPublisher
from acceptance.oracle import AGGREGATED_WITH_M3, CsvFixture, OracleMessage, StreamOracle
from acceptance.rest import GatewayApi
from acceptance.setconfig import SetSettings

INSTRUMENT = "EURUSD"
FIXTURE = "EURUSD_M1_utc.csv"
GATEWAY_URL = "http://gateway:8080"
WEBSOCKET_URL = "ws://gateway:8080/ws"
MARKET_DATA_URL = "http://market-data:8080"
MANAGEMENT_URL = "http://strategy-management:8080"
OUTCOMES_URL = "http://strategy-outcomes:8080"
ACCOUNT_DIR = "account"
PRODUCERS = {
    "candles": ("market-data", "kafka_market_data_password"),
    "events": ("strategy-execution", "kafka_strategy_execution_password"),
    "runs": ("strategy-management", "kafka_strategy_management_password"),
}


class ProducerAccounts:
    """Kafka publishers with the account of the service that produces each topic (contracts/streams.md)."""

    def __init__(self, settings: SetSettings, secrets: SecretFiles) -> None:
        """Connect to the set's Kafka with the throwaway secrets of the run."""
        self._settings = settings
        self._secrets = secrets

    def publisher(self, producer: str) -> KafkaPublisher:
        """A publisher with the account of producer (candles, events, runs)."""
        account, secret = PRODUCERS[producer]
        credentials = KafkaCredentials(account, self._secrets.read(secret))
        return KafkaPublisher(self._settings.kafka_bootstrap, credentials)


@pytest.fixture(scope="session")
def account(set_settings: SetSettings) -> ThrowawayAccount:
    """The throwaway application account of the run (SET_ACCOUNT=1)."""
    return ThrowawayAccount.from_directory(set_settings.run_dir / ACCOUNT_DIR)


@pytest.fixture
def anonymous(validator: ContractValidator) -> GatewayApi:
    """The gateway's REST API without a session."""
    return GatewayApi(GATEWAY_URL, validator, "rest:gateway")


@pytest.fixture
def api(validator: ContractValidator, account: ThrowawayAccount) -> GatewayApi:
    """The gateway's REST API with a new session of the throwaway account."""
    client = GatewayApi(GATEWAY_URL, validator, "rest:gateway")
    reply = client.login(account)
    assert reply.status_code == 200, f"login failed: {reply.body}"
    return client


@pytest.fixture(scope="session")
def market_data_direct(validator: ContractValidator) -> GatewayApi:
    """The market-data stub, called directly (what the gateway must relay)."""
    return GatewayApi(MARKET_DATA_URL, validator, "rest:stub-market-data")


@pytest.fixture(scope="session")
def management_direct(validator: ContractValidator) -> GatewayApi:
    """The strategy-management stub, called directly."""
    return GatewayApi(MANAGEMENT_URL, validator, "rest:stub-strategy-management")


@pytest.fixture(scope="session")
def outcomes_direct(validator: ContractValidator) -> GatewayApi:
    """The strategy-outcomes stub, called directly."""
    return GatewayApi(OUTCOMES_URL, validator, "rest:stub-strategy-outcomes")


@pytest.fixture(scope="session")
def oracle_messages(set_settings: SetSettings) -> list[OracleMessage]:
    """The oracle's stream of the EURUSD fixture."""
    return StreamOracle(CsvFixture(set_settings.fixture_dir / FIXTURE).rows).messages


@pytest.fixture
def candle_feed(
    set_settings: SetSettings,
    secret_files: SecretFiles,
    validator: ContractValidator,
    oracle_messages: list[OracleMessage],
) -> CandleFeed:
    """The oracle's candle stream, published with the account of market-data (a new feed per check)."""
    return CandleFeed(
        ProducerAccounts(set_settings, secret_files).publisher("candles"),
        validator,
        INSTRUMENT,
        oracle_messages,
    )


@pytest.fixture(scope="session")
def oracle_messages_with_m3(set_settings: SetSettings) -> list[OracleMessage]:
    """The oracle's stream of the EURUSD fixture as market-data of iteration 4 publishes it (with M3)."""
    return StreamOracle(CsvFixture(set_settings.fixture_dir / FIXTURE).rows, AGGREGATED_WITH_M3).messages


@pytest.fixture
def m3_candle_feed(
    set_settings: SetSettings,
    secret_files: SecretFiles,
    validator: ContractValidator,
    oracle_messages_with_m3: list[OracleMessage],
) -> CandleFeed:
    """The oracle's candle stream with M3, published with market-data's account (a new feed per check)."""
    return CandleFeed(
        ProducerAccounts(set_settings, secret_files).publisher("candles"),
        validator,
        INSTRUMENT,
        oracle_messages_with_m3,
    )


@pytest.fixture(scope="session")
def event_producer(
    set_settings: SetSettings, secret_files: SecretFiles, validator: ContractValidator
) -> ExecutorPlayer:
    """Strategy events, published with the account of strategy-execution."""
    return ExecutorPlayer(ProducerAccounts(set_settings, secret_files).publisher("events"), validator)


@pytest.fixture(scope="session")
def run_producer(
    set_settings: SetSettings, secret_files: SecretFiles, validator: ContractValidator
) -> RunPublisher:
    """Run state changes, published with the account of strategy-management."""
    return RunPublisher(ProducerAccounts(set_settings, secret_files).publisher("runs"), validator)


@pytest.fixture(scope="session")
def gateway_log(bridge: HostBridge, set_settings: SetSettings) -> GatewayLogReader:
    """The gateway's container log."""
    return GatewayLogReader(bridge, HostFacts(set_settings.facts_dir))


@pytest.fixture(scope="session")
def metrics() -> GatewayMetrics:
    """The gateway's /metrics."""
    return GatewayMetrics(f"{GATEWAY_URL}/metrics")
