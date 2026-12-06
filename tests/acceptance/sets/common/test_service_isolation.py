"""Checks of every service set on the isolation of its own services: user, secrets, Docker socket (AC-I2-14).

The facts come from the runner on the host (`collect-service-facts`); the rules: acceptance/servicefacts.py.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from acceptance.bridge import HostBridge
from acceptance.hostfacts import HostFacts
from acceptance.servicefacts import SecretValues, ServiceFacts, ServiceIsolationRules
from acceptance.setconfig import SetSettings

BRIDGE_TIMEOUT_S = 180.0
SERVICE_LIST_FACT = "service-list.txt"


@pytest.fixture(scope="module")
def service_facts(set_settings: SetSettings, bridge: HostBridge) -> list[ServiceFacts]:
    """The facts of every own service of the set (the stubs excluded)."""
    bridge.perform("collect-service-facts", BRIDGE_TIMEOUT_S)
    facts = HostFacts(set_settings.facts_dir)
    names = facts.text(SERVICE_LIST_FACT).split()
    assert names, "the set has no service of its own"
    return [ServiceFacts.from_document(facts.json(f"service-{name}.json")) for name in names]


@pytest.fixture(scope="module")
def rules(set_settings: SetSettings) -> ServiceIsolationRules:
    """The rules, with the throwaway secrets of this run."""
    files = [path for path in Path(set_settings.secrets_dir).iterdir() if path.is_file()]
    secrets = SecretValues(path.read_text(encoding="utf-8") for path in files)
    assert len(secrets) > 0, "no secret of the run is long enough to be searched for"
    return ServiceIsolationRules(secrets)


def _all(violations: Iterator[list[str]]) -> list[str]:
    return [line for lines in violations for line in lines]


@pytest.mark.kind("behaviour")
def test_AC_I2_14_service_main_process_is_not_root(
    service_facts: list[ServiceFacts], rules: ServiceIsolationRules
) -> None:
    """No process of an own service of the set runs with user id 0."""
    problems = _all(rules.user_violations(facts) for facts in service_facts)
    assert not problems, "\n".join(problems)


@pytest.mark.kind("behaviour")
def test_AC_I2_14_service_has_no_secret_in_image_or_environment(
    service_facts: list[ServiceFacts], rules: ServiceIsolationRules
) -> None:
    """No secret value of the run is in the environment, the image configuration or the image history."""
    problems = _all(rules.secret_violations(facts) for facts in service_facts)
    assert not problems, "\n".join(problems)


@pytest.mark.kind("behaviour")
def test_AC_I2_14_service_does_not_mount_the_docker_socket(
    service_facts: list[ServiceFacts], rules: ServiceIsolationRules
) -> None:
    """No own service of the set mounts or binds the Docker socket."""
    problems = _all(rules.socket_violations(facts) for facts in service_facts)
    assert not problems, "\n".join(problems)
