"""pytest wiring of the acceptance sets (docs/design-i4.md, "Acceptance suite: sets").

run-set.sh runs pytest with --confcutdir=/acceptance/sets, so the conftest of the iteration 3 suite is not
loaded. Every check validates what it observes through the library's contract validator; a contract violation
that a stub of the set receives while a check runs fails that check (NC-I4-04).
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from acceptance.account import SecretFiles
from acceptance.bridge import HostBridge
from acceptance.contracts import ContractValidator, ValidationLedger
from acceptance.setconfig import SetSettings
from acceptance.setresults import CheckIdentifier, SetResultWriter
from acceptance.stubclient import StubClient

EXPECTED_VIOLATION_MARKER = "stub_violation_expected"
VALIDATION_LEDGER = "validation.jsonl"


def pytest_configure(config: pytest.Config) -> None:
    """Register the result writer and the marker of checks that provoke violations on purpose."""
    config.addinivalue_line(
        "markers", f"{EXPECTED_VIOLATION_MARKER}: the check sends a violating request to a stub on purpose"
    )
    config.pluginmanager.register(
        SetResultWriter(SetSettings.from_environment().run_dir), "set-result-writer"
    )


@pytest.fixture(scope="session")
def set_settings() -> SetSettings:
    """Settings of this set run."""
    return SetSettings.from_environment()


@pytest.fixture(scope="session")
def ledger(set_settings: SetSettings) -> ValidationLedger:
    """Every validation of the run (AC-I4-14)."""
    return ValidationLedger(set_settings.data_dir / VALIDATION_LEDGER)


@pytest.fixture(scope="session")
def validator(set_settings: SetSettings, ledger: ValidationLedger) -> ContractValidator:
    """The library's contract validator, recording into the ledger of the run."""
    return ContractValidator(set_settings.contracts_dir, ledger)


@pytest.fixture(autouse=True)
def attribute_validations_to_check(request: pytest.FixtureRequest, validator: ContractValidator) -> None:
    """Label the ledger entries of a test with its check identifier."""
    validator.enter_scope(CheckIdentifier.of(request.node.name) or "unscoped")


@pytest.fixture(scope="session")
def bridge(set_settings: SetSettings) -> HostBridge:
    """Requests to the runner on the host (stack operations, facts)."""
    return HostBridge(set_settings.bridge_dir)


@pytest.fixture(scope="session")
def secret_files(set_settings: SetSettings) -> SecretFiles:
    """The throwaway secrets of the set's project."""
    return SecretFiles(set_settings.secrets_dir)


@pytest.fixture(scope="session")
def stubs(set_settings: SetSettings) -> dict[str, StubClient]:
    """The stubs of the set, by the role (service) they replace."""
    return {role: StubClient(role, url) for role, url in set_settings.stub_urls.items()}


@pytest.fixture(autouse=True)
def stub_contract_guard(request: pytest.FixtureRequest, stubs: dict[str, StubClient]) -> Iterator[None]:
    """Fail the check during which a stub of the set received a request that breaks the contract."""
    marks = {role: client.request_count() for role, client in stubs.items()}
    yield
    if request.node.get_closest_marker(EXPECTED_VIOLATION_MARKER) is not None:
        return
    found = [violation for role, client in stubs.items() for violation in client.violations(marks[role])]
    if found:
        pytest.fail("contract violation received by a stub: " + " | ".join(v.describe() for v in found))
