"""`make dev-apply` (apply.sh, the script of the service's group) and the build step of `make dev-up`."""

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
  *" ps --status running --services") printf '%s\\n' $FAKE_RUNNING ;;
  *" ps -q "*) echo "container-id" ;;
  "inspect "*) echo "running healthy" ;;
esac
exit 0
"""


class Run:
    """The apply scripts with a fake docker on PATH that logs every call and a temporary working copy."""

    def __init__(self, root: Path, running: str) -> None:
        bin_dir = root / "bin"
        bin_dir.mkdir()
        docker = bin_dir / "docker"
        docker.write_text(FAKE_DOCKER, encoding="utf-8")
        docker.chmod(docker.stat().st_mode | stat.S_IXUSR)
        self.log = root / "docker.log"
        self.log.touch()
        self.source = root / "copy"
        self.source.mkdir()
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "FAKE_DOCKER_LOG": str(self.log),
            "FAKE_RUNNING": running,
            "DEV_COMPOSE": COMPOSE,
            "DEV_SRC_GATEWAY": str(self.source),
            "DEV_SRC_WEB": str(self.source),
            "WAIT_TIMEOUT_S": "2",
        }

    def script(self, name: str, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(APPLY / name), *arguments], capture_output=True, text=True, env=self.env, check=False
        )

    def calls(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize(
    ("service", "command"),
    [
        ("strategy-outcomes", "restart strategy-outcomes"),
        ("strategy-outcomes-worker", "restart strategy-outcomes-worker"),
        ("strategy-management", "restart strategy-management"),
        ("strategy-management-worker", "restart strategy-management-worker"),
        ("market-data", "build market-data"),
        ("strategy-execution", "restart --timeout 10 strategy-execution"),
    ],
)
def test_apply_runs_the_script_of_the_group(tmp_path: Path, service: str, command: str) -> None:
    run = Run(tmp_path, service)

    result = run.script("apply.sh", service)

    assert result.returncode == 0, result.stderr
    assert f"{ARGS} {command}" in run.calls()
    assert "applied in" in result.stdout


def test_apply_of_gateway_compiles_and_restarts_it(tmp_path: Path) -> None:
    run = Run(tmp_path, "gateway")

    result = run.script("apply.sh", "gateway")

    assert result.returncode == 0, result.stderr
    assert any(call.startswith("run --rm ") and "gateway:dev" in call for call in run.calls())
    assert f"{ARGS} restart --timeout 10 gateway" in run.calls()


def test_apply_of_web_builds_the_files(tmp_path: Path) -> None:
    run = Run(tmp_path, "web")

    result = run.script("apply.sh", "web")

    assert result.returncode == 0, result.stderr
    assert any(call.startswith("run --rm ") and "web-build:dev" in call for call in run.calls())


@pytest.mark.parametrize("service", ["postgres", "kafka", "web-extra"])
def test_apply_refuses_a_service_without_an_apply(tmp_path: Path, service: str) -> None:
    run = Run(tmp_path, "")

    result = run.script("apply.sh", service)

    assert result.returncode == 2
    assert f"'{service}' is not a service with an apply" in result.stderr
    assert run.calls() == []


def test_apply_needs_the_service(tmp_path: Path) -> None:
    run = Run(tmp_path, "")

    result = run.script("apply.sh")

    assert result.returncode != 0
    assert "usage" in result.stderr
    assert run.calls() == []


def test_prebuild_builds_gateway_and_web_when_they_start(tmp_path: Path) -> None:
    run = Run(tmp_path, "")

    result = run.script("prebuild.sh", "kafka", "gateway", "redis", "web")

    assert result.returncode == 0, result.stderr
    runs = [call for call in run.calls() if call.startswith("run --rm ")]
    assert len(runs) == 2
    assert "gateway:dev" in runs[0]
    assert "web-build:dev" in runs[1]
    assert (run.source / "services/gateway/dist").is_dir()
    assert (run.source / "services/web/dist").is_dir()


def test_prebuild_touches_no_container_when_neither_starts(tmp_path: Path) -> None:
    run = Run(tmp_path, "")

    result = run.script("prebuild.sh", "kafka", "postgres", "strategy-outcomes")

    assert result.returncode == 0, result.stderr
    assert run.calls() == []


def test_prebuild_does_not_restart_a_gateway_that_is_not_running(tmp_path: Path) -> None:
    run = Run(tmp_path, "kafka")

    result = run.script("prebuild.sh", "gateway")

    assert result.returncode == 0, result.stderr
    assert not [call for call in run.calls() if " restart " in call or " up " in call]
