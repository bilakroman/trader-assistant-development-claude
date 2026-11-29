"""Fixtures of the system set: the whole stack in ta-test, driven as in iteration 3 (through web on the test
ports).

The shared fixtures (validator, ledger, bridge, secret files) come from sets/conftest.py; these add the
settings of the stack, the facts the runner collected on the host, the throwaway account, REST clients through
web and the fixture files. Every fixture is created only when a check uses it, so the final session (facts
only, no network) needs none of the stack's addresses.
"""

from __future__ import annotations

import pytest

from acceptance.account import SecretFiles, ThrowawayAccount
from acceptance.candlereader import CandleReader, SourceReader
from acceptance.config import DeployDefaults, Settings
from acceptance.contracts import ContractValidator
from acceptance.history import HistoryQuery
from acceptance.hostfacts import HostFacts
from acceptance.observability import GrafanaClient
from acceptance.observations import ObservationStore
from acceptance.oracle import CsvFixture, StreamOracle
from acceptance.rest import GatewayApi
from acceptance.runs import RunApi
from acceptance.setconfig import SetSettings
from acceptance.stackconfig import StackConfig


@pytest.fixture(scope="session")
def settings() -> Settings:
    """Addresses and directories of the stack under test."""
    return Settings.from_environment()


@pytest.fixture(scope="session")
def host_facts(set_settings: SetSettings) -> HostFacts:
    """Facts the runner collected on the host (facts/ of the run)."""
    return HostFacts(set_settings.facts_dir)


@pytest.fixture(scope="session")
def observations(set_settings: SetSettings) -> ObservationStore:
    """Observations the checks keep for later checks (data/ of the run)."""
    return ObservationStore(set_settings.data_dir)


@pytest.fixture(scope="session")
def deploy_defaults(settings: Settings) -> DeployDefaults:
    """Default configuration of the stack (deploy/.env.example)."""
    return DeployDefaults(settings.deploy_defaults_file)


@pytest.fixture(scope="session")
def history(deploy_defaults: DeployDefaults) -> HistoryQuery:
    """Request builder for the synthetic history."""
    return HistoryQuery(deploy_defaults)


@pytest.fixture(scope="session")
def account(settings: Settings) -> ThrowawayAccount:
    """The throwaway application account of this run."""
    return ThrowawayAccount.from_directory(settings.account_dir)


@pytest.fixture
def api(settings: Settings, validator: ContractValidator, account: ThrowawayAccount) -> GatewayApi:
    """A REST client with a fresh session, through web."""
    client = GatewayApi(settings.web_url, validator, "rest:web")
    reply = client.login(account)
    assert reply.status_code == 200, f"the harness could not log in: {reply.body}"
    return client


@pytest.fixture
def runs(api: GatewayApi) -> RunApi:
    """Runs through the public REST API with a fresh session."""
    return RunApi(api)


@pytest.fixture(scope="session")
def grafana(settings: Settings, secret_files: SecretFiles) -> GrafanaClient:
    """Grafana (and Loki behind it) with the administrator account of the test stack."""
    return GrafanaClient(settings.grafana_url, secret_files.read("grafana_admin_password"))


@pytest.fixture
def stack_config(settings: Settings) -> StackConfig:
    """The configuration the runner applied to the stack last (stack.env of the run)."""
    return StackConfig.read(settings.stack_env_file)


@pytest.fixture(scope="session")
def eurusd(settings: Settings) -> CsvFixture:
    """The EURUSD fixture file."""
    return CsvFixture(settings.fixture_dir / "EURUSD_M1_utc.csv")


@pytest.fixture(scope="session")
def gbpusd(settings: Settings) -> CsvFixture:
    """The GBPUSD fixture file."""
    return CsvFixture(settings.fixture_dir / "GBPUSD_M1_utc.csv")


@pytest.fixture(scope="session")
def oracle(eurusd: CsvFixture) -> StreamOracle:
    """The expected stream of the EURUSD fixture."""
    return StreamOracle(eurusd.rows)


@pytest.fixture
def sources(api: GatewayApi) -> SourceReader:
    """GET /api/v1/source with a fresh session."""
    return SourceReader(api)


@pytest.fixture
def reader(api: GatewayApi, stack_config: StackConfig) -> CandleReader:
    """Candle reads of the stack's instrument with a fresh session."""
    return CandleReader(api, stack_config.instrument)


@pytest.fixture
def internal_api(settings: Settings, validator: ContractValidator) -> GatewayApi:
    """A client of the internal endpoints of market-data (backend network, no session)."""
    return GatewayApi(settings.market_data_url, validator, "rest:market-data-internal")
