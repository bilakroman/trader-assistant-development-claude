"""Fixtures of the market-data set: the service's REST API, host operations, fixture and oracle."""

from __future__ import annotations

from pathlib import Path

import pytest

from acceptance.bridge import HostBridge
from acceptance.candlereader import CandleReader, ImportedReader, SourceReader
from acceptance.config import DeployDefaults
from acceptance.contracts import ContractValidator
from acceptance.hostfacts import HostFacts
from acceptance.marketset import MarketDataHost
from acceptance.oracle import CsvFixture, StreamOracle
from acceptance.rest import GatewayApi
from acceptance.setconfig import SetSettings

MARKET_DATA_URL = "http://market-data:8080"
DEPLOY_DEFAULTS_FILE = Path("/deploy/.env.example")
EURUSD_FILE = "EURUSD_M1_utc.csv"
GBPUSD_FILE = "GBPUSD_M1_utc.csv"
INSTRUMENT = "EURUSD"


@pytest.fixture(scope="session")
def market_api(validator: ContractValidator) -> GatewayApi:
    """REST of market-data itself (no gateway, no session); every answer is validated."""
    return GatewayApi(MARKET_DATA_URL, validator, "rest:market-data")


@pytest.fixture(scope="session")
def sources(market_api: GatewayApi) -> SourceReader:
    """GET /api/v1/source of market-data."""
    return SourceReader(market_api)


@pytest.fixture(scope="session")
def reader(market_api: GatewayApi) -> CandleReader:
    """GET /api/v1/candles of EURUSD at market-data."""
    return CandleReader(market_api, INSTRUMENT)


@pytest.fixture(scope="session")
def internal(market_api: GatewayApi) -> ImportedReader:
    """GET /internal/v1/imported-candles of EURUSD."""
    return ImportedReader(market_api, INSTRUMENT)


@pytest.fixture(scope="session")
def host_facts(set_settings: SetSettings) -> HostFacts:
    """Facts the operations of sets/market-data/ops.sh left on the host."""
    return HostFacts(set_settings.facts_dir)


@pytest.fixture(scope="session")
def market_host(bridge: HostBridge, host_facts: HostFacts) -> MarketDataHost:
    """Configuration, start and stop of market-data, the import command, database facts."""
    return MarketDataHost(bridge, host_facts)


@pytest.fixture(scope="session")
def deploy_defaults() -> DeployDefaults:
    """The default configuration of the stack (deploy/.env.example)."""
    return DeployDefaults(DEPLOY_DEFAULTS_FILE)


@pytest.fixture(scope="session")
def eurusd(set_settings: SetSettings) -> CsvFixture:
    """The EURUSD fixture file."""
    return CsvFixture(set_settings.fixture_dir / EURUSD_FILE)


@pytest.fixture(scope="session")
def gbpusd(set_settings: SetSettings) -> CsvFixture:
    """The GBPUSD fixture file."""
    return CsvFixture(set_settings.fixture_dir / GBPUSD_FILE)


@pytest.fixture(scope="session")
def oracle(eurusd: CsvFixture) -> StreamOracle:
    """The oracle's stream of the EURUSD fixture."""
    return StreamOracle(eurusd.rows)
