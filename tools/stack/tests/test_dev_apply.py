"""The apply scripts of tools/stack/dev-apply, run with a fake `docker` that records every call."""

import os
import stat
import subprocess
from pathlib import Path

import pytest

APPLY = Path(__file__).resolve().parent.parent / "dev-apply"
COMPOSE = "docker compose -p ta-dev -f deploy/compose.yaml"
ARGS = COMPOSE.removeprefix("docker ")
FAKE_DOCKER = """#!/bin/sh
echo "$*" >> "$FAKE_DOCKER_LOG"
case "$*" in
  *" ps -q "*) echo "container-of-${FAKE_DOCKER_LAST:-x}" ;;
  "inspect "*) echo "${FAKE_DOCKER_STATUS:-running healthy}" ;;
esac
exit 0
"""


class Sandbox:
    """A fake docker on PATH that logs the calls."""

    def __init__(self, root: Path) -> None:
        bin_dir = root / "bin"
        bin_dir.mkdir()
        docker = bin_dir / "docker"
        docker.write_text(FAKE_DOCKER, encoding="utf-8")
        docker.chmod(docker.stat().st_mode | stat.S_IXUSR)
        self.log = root / "docker.log"
        self.log.touch()
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "FAKE_DOCKER_LOG": str(self.log),
            "DEV_COMPOSE": COMPOSE,
            "WAIT_TIMEOUT_S": "2",
            "POLL_INTERVAL_S": "1",
        }

    def run(self, script: str, *arguments: str, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(APPLY / script), *arguments],
            capture_output=True,
            text=True,
            env={**self.env, **env},
            check=False,
        )

    def calls(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines()


@pytest.fixture
def sandbox(tmp_path: Path) -> Sandbox:
    return Sandbox(tmp_path)


def test_php_restarts_only_the_named_service(sandbox: Sandbox) -> None:
    result = sandbox.run("php.sh", "strategy-outcomes")

    assert result.returncode == 0, result.stderr
    assert f"{ARGS} restart strategy-outcomes" in sandbox.calls()
    assert all("strategy-outcomes" in call or call.startswith("inspect") for call in sandbox.calls())
    assert "applied in" in result.stdout


def test_php_does_not_stop_down_or_recreate_anything(sandbox: Sandbox) -> None:
    sandbox.run("php.sh", "strategy-management")

    forbidden = (" down", " stop", " rm", " up", " kill")
    assert not [call for call in sandbox.calls() if any(word in call for word in forbidden)]


def test_go_builds_and_recreates_only_the_named_service_without_dependencies(sandbox: Sandbox) -> None:
    result = sandbox.run("go.sh", "market-data")

    assert result.returncode == 0, result.stderr
    calls = sandbox.calls()
    assert f"{ARGS} build market-data" in calls
    assert f"{ARGS} up -d --no-deps market-data" in calls
    assert not [call for call in calls if " down" in call or " stop" in call or " restart" in call]


@pytest.mark.parametrize("script", ["php.sh", "go.sh", "wait-healthy.sh"])
def test_the_service_is_required(sandbox: Sandbox, script: str) -> None:
    result = sandbox.run(script)

    assert result.returncode != 0
    assert "usage" in result.stderr
    assert sandbox.calls() == []


def test_the_compose_command_is_required(sandbox: Sandbox) -> None:
    result = sandbox.run("php.sh", "strategy-outcomes", DEV_COMPOSE="")

    assert result.returncode != 0
    assert "DEV_COMPOSE" in result.stderr


def test_a_stopped_container_fails_the_apply(sandbox: Sandbox) -> None:
    result = sandbox.run("php.sh", "strategy-outcomes", FAKE_DOCKER_STATUS="exited ")

    assert result.returncode == 1
    assert "stopped" in result.stderr


def test_a_container_that_never_gets_healthy_fails_after_the_timeout(sandbox: Sandbox) -> None:
    result = sandbox.run("go.sh", "market-data", FAKE_DOCKER_STATUS="running starting")

    assert result.returncode == 1
    assert "not healthy" in result.stderr
