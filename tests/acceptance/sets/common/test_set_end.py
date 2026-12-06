"""Checks of every service set that run after the set's own checks: NC-I4-04, AC-I4-14 and, last, AC-I4-03."""

from __future__ import annotations

from pathlib import Path

import pytest

from acceptance.bridge import HostBridge
from acceptance.contracts import ContractValidator, ValidationLedger
from acceptance.setconfig import SetSettings
from acceptance.settable import ContainerFacts, SetTable
from acceptance.stubclient import LocalStub, StubClient
from acceptance.stubproof import StubViolationProof

BRIDGE_TIMEOUT_S = 120.0
CONTAINERS_FACT = "containers.txt"
CODE_DIR = Path(__file__).resolve().parents[2]
PROBE = Path(__file__).resolve().parent / "probes" / "probe_stub_violation.py"
LOCAL_STUB_ROLE = "strategy-outcomes"
LOCAL_STUB_PORT = 18080


@pytest.mark.kind("tool")
@pytest.mark.stub_violation_expected
def test_NC_I4_04_stub_refuses_violation_and_fails_the_check(
    set_settings: SetSettings, stubs: dict[str, StubClient], validator: ContractValidator
) -> None:
    """Each stub of the set refuses a violating request and records it; the check that sent it fails with it.

    A set without a stub container (strategy-outcomes, strategy-management, market-data) proves the same on
    a stub process inside the acceptance container (sent to the stub directly, as NC-I4-04 allows).
    """
    if stubs:
        proofs = {
            role: StubViolationProof(client, set_settings.stub_urls[role], validator)
            for role, client in stubs.items()
        }
        violations = {role: proof.refused_and_recorded() for role, proof in proofs.items()}
        first = sorted(proofs)[0]
        proofs[first].owning_check_fails(PROBE, CODE_DIR, set_settings.set_name, violations[first])
        return
    local = LocalStub(
        LOCAL_STUB_ROLE,
        LOCAL_STUB_PORT,
        CODE_DIR,
        {
            "CONTRACTS_DIR": str(set_settings.contracts_dir),
            "FIXTURE_DIR": str(set_settings.fixture_dir),
            "STUB_RECORD_DIR": str(set_settings.run_dir / "stubs"),
        },
    )
    with local as client:
        proof = StubViolationProof(client, local.url, validator)
        proof.owning_check_fails(PROBE, CODE_DIR, set_settings.set_name, proof.refused_and_recorded())


@pytest.mark.kind("behaviour")
def test_AC_I4_14_observed_payloads_validate(ledger: ValidationLedger) -> None:
    """Every message, REST answer and frame the set observed or produced validated against /contracts."""
    summary = ledger.summary()
    assert not summary.invalid, f"invalid payloads: {list(summary.invalid)[:5]}"


@pytest.mark.kind("tool")
def test_AC_I4_03_set_isolation(set_settings: SetSettings, bridge: HostBridge) -> None:
    """The project holds exactly the containers of the set's row of the design table; no host port is open."""
    bridge.request("collect-containers", BRIDGE_TIMEOUT_S)
    facts = ContainerFacts(set_settings.facts_dir / CONTAINERS_FACT)
    row = SetTable.row(set_settings.set_name)
    services = facts.services()
    assert services <= row.allowed(), f"containers outside the set's row: {sorted(services - row.allowed())}"
    assert row.required() <= services, (
        f"containers of the row that were not started: {sorted(row.required() - services)}"
    )
    published = [f"{c.name}: {', '.join(c.published_ports)}" for c in facts.containers if c.published_ports]
    assert not published, f"host ports published by a service set: {published}"
