"""pytest wiring: shared fixtures and the recorder that stores the result of every check."""

from __future__ import annotations

import pytest

from acceptance.catalog import CheckCatalog
from acceptance.config import DeployDefaults, Settings
from acceptance.contracts import ContractValidator, ValidationLedger
from acceptance.history import HistoryQuery
from acceptance.hostfacts import HostFacts
from acceptance.observations import ObservationStore
from acceptance.reporting import RESULTS_FILE
from acceptance.results import FAIL, PASS, CheckResult, ResultStore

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
