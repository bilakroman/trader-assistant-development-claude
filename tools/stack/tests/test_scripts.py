"""The guards and the clean scripts of tools/stack, run on a copy of the scripts with a fake `docker`."""

import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

STACK = Path(__file__).resolve().parent.parent
SCRIPTS = ("dev-guard.sh", "clean-dev.sh", "guard.sh", "clean-test.sh", "secrets-root.sh")
FAKE_DOCKER = Path(__file__).resolve().parent / "fake_docker.py"
# The tools image has no git: `git rev-parse --git-common-dir` answers with the .git of the main working copy.
FAKE_GIT = """#!/bin/sh
echo "$FAKE_GIT_COMMON_DIR"
"""


class Sandbox:
    """A repository root with the scripts in tools/stack, a fake docker on PATH and its state."""

    def __init__(self, root: Path) -> None:
        self.root = root / "repo"
        self.stack = self.root / "tools" / "stack"
        self.stack.mkdir(parents=True)
        for script in SCRIPTS:
            shutil.copy2(STACK / script, self.stack / script)
        bin_dir = root / "bin"
        bin_dir.mkdir()
        docker = bin_dir / "docker"
        shutil.copy2(FAKE_DOCKER, docker)
        docker.chmod(docker.stat().st_mode | stat.S_IXUSR)
        git = bin_dir / "git"
        git.write_text(FAKE_GIT, encoding="utf-8")
        git.chmod(0o755)
        self.main = root / "main"
        self.state = root / "docker-state.json"
        self.log = root / "docker.log"
        self.log.touch()
        self.deploy_secrets = self.main / "secrets" / "deploy"
        self.secrets = self.deploy_secrets / "dev"
        self._env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "FAKE_DOCKER_STATE": str(self.state),
            "FAKE_DOCKER_LOG": str(self.log),
            "FAKE_GIT_COMMON_DIR": str(self.main / ".git"),
        }
        self.objects({}, {}, {})

    def objects(
        self,
        containers: dict[str, str],
        networks: dict[str, str],
        volumes: dict[str, str],
        relabel: dict[str, str] | None = None,
    ) -> None:
        state = {"containers": containers, "networks": networks, "volumes": volumes, "relabel": relabel or {}}
        self.state.write_text(json.dumps(state), encoding="utf-8")

    def remaining(self) -> dict[str, dict[str, str]]:
        state: dict[str, dict[str, str]] = json.loads(self.state.read_text(encoding="utf-8"))
        return {kind: state[kind] for kind in ("containers", "networks", "volumes")}

    def run(self, script: str, *arguments: str, confirm: bool = False) -> subprocess.CompletedProcess[str]:
        env = {**self._env, "CONFIRM": "1" if confirm else ""}
        return subprocess.run(
            [str(self.stack / script), *arguments], capture_output=True, text=True, env=env, check=False
        )


@pytest.fixture
def sandbox(tmp_path: Path) -> Sandbox:
    return Sandbox(tmp_path)


def mixed_projects(sandbox: Sandbox) -> None:
    sandbox.objects(
        containers={
            "ta-dev-postgres-1": "ta-dev",
            "ta-test-x-postgres-1": "ta-test-x",
            "prod-1": "trader-assistant",
        },
        networks={"ta-dev_backend": "ta-dev", "ta-test-x_backend": "ta-test-x"},
        volumes={"ta-dev_postgres-data": "ta-dev", "trader-assistant_postgres-data": "trader-assistant"},
    )


def test_dev_guard_accepts_the_dev_project(sandbox: Sandbox) -> None:
    result = sandbox.run("dev-guard.sh", "ta-dev", str(sandbox.secrets))

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("project", "reason"),
    [
        ("trader-assistant", "production project"),
        ("ta-test", "test project"),
        ("ta-test-strategy-outcomes", "test project"),
        ("ta-dev2", "not the dev project"),
        ("other", "not the dev project"),
    ],
)
def test_dev_guard_refuses_every_other_project(sandbox: Sandbox, project: str, reason: str) -> None:
    result = sandbox.run("dev-guard.sh", project, str(sandbox.secrets))

    assert result.returncode == 1
    assert reason in result.stderr


@pytest.mark.parametrize("requested", ["trader-assistant", "ta-test-x", "other"])
def test_dev_guard_refuses_a_requested_project_that_is_not_dev(sandbox: Sandbox, requested: str) -> None:
    result = sandbox.run("dev-guard.sh", "ta-dev", str(sandbox.secrets), requested)

    assert result.returncode == 1
    assert f"'{requested}'" in result.stderr


def test_dev_guard_accepts_a_requested_dev_project(sandbox: Sandbox) -> None:
    result = sandbox.run("dev-guard.sh", "ta-dev", str(sandbox.secrets), "ta-dev")

    assert result.returncode == 0, result.stderr


def test_the_secrets_directory_is_that_of_the_main_working_copy(sandbox: Sandbox) -> None:
    result = sandbox.run("secrets-root.sh")

    assert result.stdout == f"{sandbox.main}/secrets\n"


@pytest.mark.parametrize(
    "secrets",
    [
        "{deploy}/prod",
        "{deploy}/test/ta-dev",
        "{deploy}/dev/../prod",
        "{deploy}/dev/sub",
        "{root}/deploy/secrets",
        "{main}/elsewhere",
    ],
)
def test_dev_guard_accepts_only_the_dev_secrets_directory(sandbox: Sandbox, secrets: str) -> None:
    chosen = secrets.format(deploy=sandbox.deploy_secrets, root=sandbox.root, main=sandbox.main)

    result = sandbox.run("dev-guard.sh", "ta-dev", chosen)

    assert result.returncode == 1
    assert "not the dev secrets directory" in result.stderr


def test_dev_guard_refuses_a_dev_directory_that_links_to_prod(sandbox: Sandbox) -> None:
    (sandbox.deploy_secrets / "prod").mkdir(parents=True)
    sandbox.secrets.symlink_to(sandbox.deploy_secrets / "prod")

    result = sandbox.run("dev-guard.sh", "ta-dev", str(sandbox.secrets))

    assert result.returncode == 1


def test_dev_guard_needs_both_arguments(sandbox: Sandbox) -> None:
    result = sandbox.run("dev-guard.sh", "ta-dev")

    assert result.returncode == 1
    assert "usage" in result.stderr


def test_test_guard_refuses_the_dev_project(sandbox: Sandbox) -> None:
    result = sandbox.run("guard.sh", "ta-dev", str(sandbox.deploy_secrets / "test" / "ta-dev"))

    assert result.returncode == 1
    assert "dev project" in result.stderr


def test_test_guard_accepts_the_directory_of_its_own_project(sandbox: Sandbox) -> None:
    result = sandbox.run("guard.sh", "ta-test-x", str(sandbox.deploy_secrets / "test" / "ta-test-x"))

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("secrets", ["prod", "dev", "test/ta-test-y", "test", "test/ta-test-x/../../prod"])
def test_test_guard_refuses_every_other_secrets_directory(sandbox: Sandbox, secrets: str) -> None:
    result = sandbox.run("guard.sh", "ta-test-x", str(sandbox.deploy_secrets / secrets))

    assert result.returncode == 1
    assert "secrets directory" in result.stderr


def test_clean_test_leaves_the_dev_project_alone(sandbox: Sandbox) -> None:
    mixed_projects(sandbox)
    for directory in ("prod", "dev", "test/ta-test-x"):
        (sandbox.deploy_secrets / directory).mkdir(parents=True)

    result = sandbox.run("clean-test.sh")

    assert result.returncode == 0, result.stderr
    remaining = sandbox.remaining()
    assert remaining["containers"] == {"ta-dev-postgres-1": "ta-dev", "prod-1": "trader-assistant"}
    assert remaining["networks"] == {"ta-dev_backend": "ta-dev"}
    assert "ta-dev" not in sandbox.log.read_text(encoding="utf-8")
    assert not (sandbox.deploy_secrets / "test" / "ta-test-x").exists()
    assert (sandbox.deploy_secrets / "prod").is_dir()
    assert (sandbox.deploy_secrets / "dev").is_dir()


def test_dev_clean_without_confirmation_lists_and_removes_nothing(sandbox: Sandbox) -> None:
    mixed_projects(sandbox)
    sandbox.secrets.mkdir(parents=True)
    before = sandbox.remaining()

    result = sandbox.run("clean-dev.sh", "ta-dev", str(sandbox.secrets))

    assert result.returncode == 1
    assert "ta-dev-postgres-1" in result.stdout
    assert "ta-dev_backend" in result.stdout
    assert "ta-dev_postgres-data" in result.stdout
    assert str(sandbox.secrets) in result.stdout
    assert "ta-test-x" not in result.stdout
    assert "CONFIRM=1" in result.stderr
    assert sandbox.remaining() == before
    assert sandbox.secrets.is_dir()


def test_dev_clean_without_objects_prints_an_empty_list_and_exits_1(sandbox: Sandbox) -> None:
    result = sandbox.run("clean-dev.sh", "ta-dev", str(sandbox.secrets))

    assert result.returncode == 1
    assert "containers: none" in result.stdout
    assert "secrets:    none" in result.stdout


def test_dev_clean_with_confirmation_removes_exactly_the_dev_project(sandbox: Sandbox) -> None:
    mixed_projects(sandbox)
    sandbox.secrets.mkdir(parents=True)
    (sandbox.secrets / "app_account").write_text("dev:hash\n", encoding="utf-8")

    result = sandbox.run("clean-dev.sh", "ta-dev", str(sandbox.secrets), confirm=True)

    assert result.returncode == 0, result.stderr
    assert sandbox.remaining() == {
        "containers": {"ta-test-x-postgres-1": "ta-test-x", "prod-1": "trader-assistant"},
        "networks": {"ta-test-x_backend": "ta-test-x"},
        "volumes": {"trader-assistant_postgres-data": "trader-assistant"},
    }
    assert not sandbox.secrets.exists()


def test_dev_clean_keeps_an_object_whose_label_changed_before_removal(sandbox: Sandbox) -> None:
    sandbox.objects(
        containers={},
        networks={},
        volumes={"ta-dev_data": "ta-dev", "ta-dev_other": "ta-dev"},
        relabel={"ta-dev_other": "trader-assistant"},
    )

    result = sandbox.run("clean-dev.sh", "ta-dev", str(sandbox.secrets), confirm=True)

    assert result.returncode == 1
    assert "kept volume ta-dev_other" in result.stderr
    assert sandbox.remaining()["volumes"] == {"ta-dev_other": "ta-dev"}


@pytest.mark.parametrize(
    "arguments",
    [("trader-assistant", "{secrets}"), ("ta-test-x", "{secrets}"), ("ta-dev", "{secrets}", "ta-test-x")],
)
def test_dev_clean_refuses_another_project_and_removes_nothing(
    sandbox: Sandbox, arguments: tuple[str, ...]
) -> None:
    mixed_projects(sandbox)
    before = sandbox.remaining()

    result = sandbox.run(
        "clean-dev.sh", *(argument.format(secrets=sandbox.secrets) for argument in arguments), confirm=True
    )

    assert result.returncode == 1
    assert "refused" in result.stderr
    assert sandbox.remaining() == before
    assert sandbox.log.read_text(encoding="utf-8") == ""
