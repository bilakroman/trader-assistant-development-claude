"""The apply scripts of tools/stack/dev-apply, run with a fake `docker` that logs every call."""

import os
import stat
import subprocess
from pathlib import Path

import pytest

APPLY = Path(__file__).resolve().parent.parent / "dev-apply"
COMPOSE = "docker compose -p ta-dev -f deploy/compose.yaml"
FAKE_DOCKER = """#!/bin/sh
echo "$*" >> "$FAKE_DOCKER_LOG"
case "$*" in
  *" ps --status running --services") printf '%s\\n' $FAKE_RUNNING ;;
esac
"""


class Run:
    """One run of an apply script with the fake docker."""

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
        }

    def script(self, name: str, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(APPLY / name), *arguments], capture_output=True, text=True, env=self.env, check=False
        )

    def calls(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines()


def named_services(calls: list[str]) -> set[str]:
    """The service names that restart and up commands of the log name (last word of the call)."""
    return {call.split()[-1] for call in calls if " restart " in call or " up " in call}


def test_python_restarts_only_the_named_service(tmp_path: Path) -> None:
    run = Run(tmp_path, "kafka strategy-execution market-data")

    result = run.script("python.sh", "strategy-execution")

    assert result.returncode == 0, result.stderr
    assert named_services(run.calls()) == {"strategy-execution"}
    assert any(" up -d --no-deps --wait " in call for call in run.calls())
    assert "applied in" in result.stdout


def test_python_refuses_a_service_that_is_not_running(tmp_path: Path) -> None:
    run = Run(tmp_path, "kafka")

    result = run.script("python.sh", "strategy-execution")

    assert result.returncode == 1
    assert "make dev-up SERVICES=strategy-execution" in result.stderr
    assert named_services(run.calls()) == set()


def test_python_needs_the_compose_command(tmp_path: Path) -> None:
    run = Run(tmp_path, "strategy-execution")
    del run.env["DEV_COMPOSE"]

    assert run.script("python.sh", "strategy-execution").returncode != 0


def test_node_compiles_in_a_one_off_container_and_restarts_only_the_service(tmp_path: Path) -> None:
    run = Run(tmp_path, "kafka gateway redis")

    result = run.script("node.sh", "gateway")

    assert result.returncode == 0, result.stderr
    calls = run.calls()
    assert any(
        call.startswith("build ") and call.endswith(str(run.source / "services/gateway")) for call in calls
    )
    assert any(call.startswith("run --rm ") and "trader-assistant/gateway:dev" in call for call in calls)
    assert named_services(calls) == {"gateway"}
    assert (run.source / "services/gateway/dist").is_dir()
    assert "applied in" in result.stdout


def test_node_without_a_container_only_compiles(tmp_path: Path) -> None:
    run = Run(tmp_path, "kafka")

    result = run.script("node.sh", "gateway")

    assert result.returncode == 0, result.stderr
    assert named_services(run.calls()) == set()
    assert "compiled" in result.stdout


def test_web_builds_the_files_and_touches_no_container(tmp_path: Path) -> None:
    run = Run(tmp_path, "gateway web")

    result = run.script("web.sh")

    assert result.returncode == 0, result.stderr
    calls = run.calls()
    assert [call.split()[0] for call in calls] == ["build", "run"]
    assert not any("compose" in call for call in calls)
    assert (run.source / "services/web/dist").is_dir()


@pytest.mark.parametrize("script", ["web.sh"])
def test_web_refuses_another_service(tmp_path: Path, script: str) -> None:
    run = Run(tmp_path, "gateway")

    result = run.script(script, "gateway")

    assert result.returncode == 2
    assert run.calls() == []
