"""AC-I6-13: the user and secrets rules fail on recorded facts of a root container, of a secret in the
environment and of a Docker socket mount, and pass on a good one. No Docker."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from acceptance.servicefacts import SecretValues, ServiceFacts, ServiceIsolationRules

SECRET = "s3cr3t-Value-0123456789"


def _document(suite_dir: Path, name: str) -> dict[str, Any]:
    path = suite_dir / "selftest" / "samples" / "service-facts" / f"{name}.json"
    document: dict[str, Any] = json.loads(path.read_text("utf-8"))
    return document


def _facts(suite_dir: Path, name: str) -> ServiceFacts:
    return ServiceFacts.from_document(_document(suite_dir, name))


@pytest.fixture
def rules() -> ServiceIsolationRules:
    """The rules with the secret that the recorded documents use."""
    return ServiceIsolationRules(SecretValues([SECRET, "short"]))


@pytest.mark.kind("tool")
def test_AC_I6_13_good_facts_pass_every_rule(suite_dir: Path, rules: ServiceIsolationRules) -> None:
    """A non-root container without a secret and without the socket has no violation."""
    facts = _facts(suite_dir, "good")
    assert rules.user_violations(facts) == []
    assert rules.secret_violations(facts) == []
    assert rules.socket_violations(facts) == []


@pytest.mark.kind("tool")
def test_AC_I6_13_root_process_fails_the_user_rule(suite_dir: Path, rules: ServiceIsolationRules) -> None:
    """A process with user id 0 is a violation."""
    violations = rules.user_violations(_facts(suite_dir, "root"))
    assert len(violations) == 2
    assert all("root process" in line for line in violations)


@pytest.mark.kind("tool")
def test_AC_I6_13_secret_in_the_environment_fails_the_secret_rule(
    suite_dir: Path, rules: ServiceIsolationRules
) -> None:
    """A secret value in the container environment is a violation; the file name of a secret is not."""
    violations = rules.secret_violations(_facts(suite_dir, "secret-in-env"))
    assert violations == ["demo: a secret value is in the container environment"]


@pytest.mark.kind("tool")
def test_AC_I6_13_secret_in_the_image_history_fails_the_secret_rule(
    suite_dir: Path, rules: ServiceIsolationRules
) -> None:
    """A secret value in a layer command of the image is a violation."""
    document = _document(suite_dir, "good")
    document["history"] = f"/bin/sh -c echo {SECRET} > /etc/token"
    violations = rules.secret_violations(ServiceFacts.from_document(document))
    assert violations == ["demo: a secret value is in the image history"]


@pytest.mark.kind("tool")
def test_AC_I6_13_docker_socket_mount_fails_the_socket_rule(
    suite_dir: Path, rules: ServiceIsolationRules
) -> None:
    """A bind of /var/run/docker.sock is a violation."""
    assert rules.socket_violations(_facts(suite_dir, "socket")) == ["demo: mounts the Docker socket"]


@pytest.mark.kind("tool")
def test_AC_I6_13_stopped_container_needs_a_numeric_non_zero_user(
    suite_dir: Path, rules: ServiceIsolationRules
) -> None:
    """A one-shot container that has exited is judged by its configured user."""
    document = _document(suite_dir, "good")
    document["inspect"]["State"]["Running"] = False
    document["inspect"]["Config"]["User"] = "root"
    assert len(rules.user_violations(ServiceFacts.from_document(document))) == 1
    document["inspect"]["Config"]["User"] = "10001:10001"
    assert rules.user_violations(ServiceFacts.from_document(document)) == []
