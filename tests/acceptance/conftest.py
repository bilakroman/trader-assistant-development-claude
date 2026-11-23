"""pytest wiring: shared fixtures and the recorder that stores the result of every check."""

from __future__ import annotations

import pytest

from acceptance.account import SecretFiles, ThrowawayAccount
from acceptance.bridge import HostBridge
from acceptance.candlereader import CandleReader, ImportedReader, SourceReader
from acceptance.catalog import CheckCatalog
from acceptance.config import DeployDefaults, Settings
from acceptance.contracts import ContractValidator, ValidationLedger
from acceptance.history import HistoryQuery
from acceptance.hostfacts import HostFacts
from acceptance.observability import GrafanaClient
from acceptance.observations import ObservationStore
from acceptance.oracle import CsvFixture, StreamOracle
from acceptance.reporting import RESULTS_FILE
from acceptance.rest import GatewayApi
from acceptance.results import FAIL, PASS, CheckResult, ResultStore
from acceptance.runs import RunApi
from acceptance.stackconfig import StackConfig

SKIPPED = "SKIP"
MAX_DETAIL_CHARS = 2000


class ResultRecorder:
    """Stores one result per check, with the duration of the host operations that belong to it added."""

    def __init__(self, store: ResultStore, facts: HostFacts) -> None:
        """Write to store; read operation durations from facts."""
        self._store = store
        self._facts = facts

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        """Record the call phase, or a failed setup."""
        check_id = CheckCatalog.identifier_in(report.nodeid)
        if check_id is None:
            return
        if report.when == "call" or (report.when == "setup" and report.failed):
            outcome = PASS if report.passed else (SKIPPED if report.skipped else FAIL)
            definition = CheckCatalog.find(check_id)
            host_seconds = self._facts.operation_seconds(definition.host_operations) if definition else 0.0
            detail = "" if report.passed else report.longreprtext[-MAX_DETAIL_CHARS:]
            self._store.add(CheckResult(check_id, outcome, report.duration + host_seconds, detail))


def pytest_configure(config: pytest.Config) -> None:
    """Register the recorder."""
    settings = Settings.from_environment()
    recorder = ResultRecorder(ResultStore(settings.run_dir / RESULTS_FILE), HostFacts(settings.facts_dir))
    config.pluginmanager.register(recorder, "acceptance-result-recorder")


@pytest.fixture(scope="session")
def settings() -> Settings:
    """Settings of this run."""
    return Settings.from_environment()


@pytest.fixture(scope="session")
def validator(settings: Settings) -> ContractValidator:
    """Schema validator that records into the ledger of the run."""
    return ContractValidator(settings.contracts_dir, ValidationLedger(settings.data_dir / "validation.jsonl"))


@pytest.fixture(scope="session")
def ledger(settings: Settings) -> ValidationLedger:
    """Read access to the validation ledger."""
    return ValidationLedger(settings.data_dir / "validation.jsonl")


@pytest.fixture(scope="session")
def host_facts(settings: Settings) -> HostFacts:
    """Facts collected by the orchestrator."""
    return HostFacts(settings.facts_dir)


@pytest.fixture(scope="session")
def observations(settings: Settings) -> ObservationStore:
    """Observations recorded by stages."""
    return ObservationStore(settings.data_dir)


@pytest.fixture(scope="session")
def deploy_defaults(settings: Settings) -> DeployDefaults:
    """Default configuration of the stack."""
    return DeployDefaults(settings.deploy_defaults_file)


@pytest.fixture(scope="session")
def history(deploy_defaults: DeployDefaults) -> HistoryQuery:
    """Request builder for the synthetic history."""
    return HistoryQuery(deploy_defaults)


@pytest.fixture(autouse=True)
def attribute_validations_to_check(request: pytest.FixtureRequest, validator: ContractValidator) -> None:
    """Label the ledger entries of a test with its check identifier."""
    validator.enter_scope(CheckCatalog.identifier_in(request.node.name) or "unscoped")


@pytest.fixture(scope="session")
def account() -> ThrowawayAccount:
    """The throwaway application account of this run."""
    return ThrowawayAccount.from_environment()


@pytest.fixture(scope="session")
def secret_files(settings: Settings) -> SecretFiles:
    """The throwaway secrets of the test stack."""
    return SecretFiles(settings.secrets_dir)


@pytest.fixture(scope="session")
def bridge(settings: Settings) -> HostBridge:
    """Requests to the host-side orchestrator."""
    return HostBridge(settings.run_dir / "bridge")


@pytest.fixture
def anonymous_api(settings: Settings, validator: ContractValidator) -> GatewayApi:
    """A REST client without a session, through web."""
    return GatewayApi(settings.web_url, validator, "rest:web")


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
    """The configuration the orchestrator applied to the stack for the checks that follow."""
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
