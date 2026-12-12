"""AC-I6-15: the dev run of one service (`run-set.sh --dev <service>`, DEV-RUN.md) without Docker or a stack.

The selection of the kinds runs on a fake catalogue of test files; the runner runs on a copy of the suite with
a stand-in for docker that records every call and knows the dev image only when DEV_IMAGE_ID is set.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from acceptance.kinds import KINDS, KindMarkerReader, KindScan
from acceptance.kindselection import KindedTest, KindSelection, UnknownKindError

SERVICE = "strategy-outcomes"
SET = "strategy-outcomes"
SET_SERVICES = (SERVICE, f"{SERVICE}-worker")
DEV_KINDS = ("behaviour", "dev")
DEV_IMAGE_ID = "sha256:0123456789abcdef"
LOAD_ABOVE_LIMIT = "6.50 4.00 3.00 2/300 12345\n"
LOAD_AT_LIMIT = "5.00 4.00 3.00 2/300 12345\n"
EXIT_REFUSED = 1
EXIT_USAGE = 2
SUITE_FILES = ("run-set.sh", "journal.sh", "journal-blocks.txt")
SECRETS_HELPER = "tools/stack/secrets-root.sh"
# docker: records every call; `image inspect` knows the dev image only with DEV_IMAGE_ID; the rest succeeds.
DOCKER_STAND_IN = """#!/bin/sh
echo "$@" >>"$DOCKER_CALLS"
if [ "$1 $2" = "image inspect" ]; then
  [ -n "$DEV_IMAGE_ID" ] || exit 1
  echo "$DEV_IMAGE_ID"
fi
exit 0
"""
SUCCESS_STAND_IN = "#!/bin/sh\nexit 0\n"
FAKE_TESTS = (
    "".join(
        f'@pytest.mark.kind("{kind}")\ndef test_of_kind_{kind}() -> None:\n    pass\n\n\n' for kind in KINDS
    )
    + "def test_without_kind() -> None:\n    pass\n"
)


class DevRunCopy:
    """run-set.sh, the journal, the service's set, sets/common and the dev overlay in a temporary tree."""

    def __init__(self, suite_dir: Path, root: Path) -> None:
        """Copy from suite_dir (tests/acceptance of the repository) into root."""
        repository = suite_dir.parents[1]
        self.suite = root / "tests" / "acceptance"
        (self.suite / "sets").mkdir(parents=True)
        for name in SUITE_FILES:
            shutil.copy2(suite_dir / name, self.suite / name)
        for name in (SET, "common"):
            shutil.copytree(
                suite_dir / "sets" / name,
                self.suite / "sets" / name,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        (root / "tools" / "stack").mkdir(parents=True)
        shutil.copy2(repository / SECRETS_HELPER, root / SECRETS_HELPER)
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        (root / "deploy" / "dev").mkdir(parents=True)
        shutil.copy2(
            repository / "deploy" / "dev" / f"{SERVICE}.yaml", root / "deploy" / "dev" / f"{SERVICE}.yaml"
        )
        self.calls = root / "docker-calls.txt"
        self.load = root / "loadavg"
        self.load.write_text(LOAD_AT_LIMIT, encoding="utf-8")
        self._root = root
        self._bin = root / "bin"
        self._bin.mkdir()
        for path, text in (
            (self._bin / "docker", DOCKER_STAND_IN),
            (self._bin / "make", SUCCESS_STAND_IN),
            (root / "deploy" / "wait-ready.sh", SUCCESS_STAND_IN),
        ):
            path.write_text(text, encoding="utf-8")
            path.chmod(0o755)

    def run(self, *arguments: str, image_id: str = "") -> subprocess.CompletedProcess[str]:
        """run-set.sh of the copy with the arguments; the dev image exists when image_id is given."""
        environment = {
            **os.environ,
            "PATH": f"{self._bin}:{os.environ['PATH']}",
            "DOCKER_CALLS": str(self.calls),
            "DEV_IMAGE_ID": image_id,
            "ACCEPTANCE_LOADAVG_FILE": str(self.load),
            "RUN_HISTORY_DIR": str(self._root / "history"),
            "LOAD_MONITOR_DIR": str(self._root / "monitor"),
        }
        return subprocess.run(
            ["bash", str(self.suite / "run-set.sh"), *arguments],
            env=environment,
            capture_output=True,
            text=True,
        )

    def docker_calls(self) -> list[str]:
        """Every recorded docker call, one line each."""
        return self.calls.read_text(encoding="utf-8").splitlines() if self.calls.exists() else []

    def run_dir(self) -> Path:
        """The run directory of the dev run of the service."""
        return self.suite / ".runs" / f"dev-{SERVICE}"


@pytest.mark.kind("tool")
def test_AC_I6_15_selection_keeps_only_behaviour_and_dev(tmp_path: Path) -> None:
    """A fake catalogue with a test of each kind and one without: only behaviour and dev are selected."""
    (tmp_path / "sets" / "fake").mkdir(parents=True)
    (tmp_path / "sets" / "fake" / "test_fake.py").write_text(FAKE_TESTS, encoding="utf-8")
    scan = KindScan(tmp_path, ["sets"], KindMarkerReader())
    tests = [KindedTest(name, marked.kind) for name, marked in scan.by_test.items()]

    partition = KindSelection(DEV_KINDS).partition(tests)

    assert sorted(test.kind or "" for test in partition.selected) == sorted(DEV_KINDS)
    assert sorted(test.kind or "none" for test in partition.left_out) == sorted(
        [kind for kind in KINDS if kind not in DEV_KINDS] + ["none"]
    )
    assert "ran behaviour sets/fake/test_fake.py::test_of_kind_behaviour" in partition.listing()
    assert "not-run prod sets/fake/test_fake.py::test_of_kind_prod" in partition.listing()


@pytest.mark.kind("tool")
def test_AC_I6_15_selection_comes_from_the_environment() -> None:
    """ACCEPTANCE_KINDS unset: no selection; an unknown kind: an error; a bad marker: no kind."""
    assert KindSelection.from_environment({}) is None
    selection = KindSelection.from_environment({"ACCEPTANCE_KINDS": "behaviour,dev"})
    assert selection is not None and selection.selects("dev") and not selection.selects("prod")
    with pytest.raises(UnknownKindError, match="other"):
        KindSelection.from_environment({"ACCEPTANCE_KINDS": "behaviour,other"})
    assert KindedTest.from_marker("t", None).kind is None
    assert KindedTest.from_marker("t", ()).kind is None
    assert KindedTest.from_marker("t", ("dev",)).kind == "dev"


@pytest.mark.kind("tool")
def test_AC_I6_15_missing_dev_image_stops_with_the_hint(suite_dir: Path, tmp_path: Path) -> None:
    """Without the dev image the run stops before any project exists and names the command that builds it."""
    copy = DevRunCopy(suite_dir, tmp_path)

    result = copy.run("--dev", SERVICE)

    assert result.returncode == EXIT_REFUSED, result.stdout + result.stderr
    assert f"make dev-up SERVICES={SERVICE}" in result.stderr
    assert copy.docker_calls() == [f"image inspect -f {{{{.Id}}}} trader-assistant/{SERVICE}:dev"]
    assert not copy.run_dir().exists()


@pytest.mark.kind("tool")
def test_AC_I6_15_load_above_five_refuses_to_start(suite_dir: Path, tmp_path: Path) -> None:
    """Above load 5 (D-082) the run refuses, says so, and calls no docker."""
    copy = DevRunCopy(suite_dir, tmp_path)
    copy.load.write_text(LOAD_ABOVE_LIMIT, encoding="utf-8")

    result = copy.run("--dev", SERVICE, image_id=DEV_IMAGE_ID)

    assert result.returncode == EXIT_REFUSED, result.stdout + result.stderr
    assert "refused: the host load is 6.50" in result.stderr
    assert copy.docker_calls() == []


@pytest.mark.kind("tool")
def test_AC_I6_15_unknown_service_lists_the_services(suite_dir: Path, tmp_path: Path) -> None:
    """A name without a dev overlay and one service set (a worker, a typo) exits 2 and lists the services."""
    copy = DevRunCopy(suite_dir, tmp_path)

    for name in (f"{SERVICE}-worker", "nope", ""):
        result = copy.run("--dev", name, image_id=DEV_IMAGE_ID)

        assert result.returncode == EXIT_USAGE, result.stdout + result.stderr
        assert f"services of the dev run: {SERVICE}" in result.stderr
    assert copy.docker_calls() == []


@pytest.mark.kind("tool")
def test_AC_I6_15_dev_run_uses_the_dev_image_without_building_it(suite_dir: Path, tmp_path: Path) -> None:
    """The dev image is looked up, never built; overlays, --no-build, kinds, compose-check used."""
    copy = DevRunCopy(suite_dir, tmp_path)

    result = copy.run("--dev", SERVICE, image_id=DEV_IMAGE_ID)

    assert result.returncode == 0, result.stdout + result.stderr
    calls = copy.docker_calls()
    builds = [call for call in calls if " build " in f" {call} "]
    assert builds and all(call.endswith(" build kafka-init acceptance") for call in builds), builds
    assert all(f"-f {copy.suite.parents[1]}/deploy/dev/{SERVICE}.yaml" in call for call in builds)
    assert all("sets/common/compose.dev-run.yaml" in call for call in builds)
    assert any(" up -d --no-build " in call for call in calls)
    checks = [call for call in calls if "ACCEPTANCE_KINDS=behaviour,dev" in call]
    assert len(checks) == 1 and " run --rm " in checks[0]
    assert sum("compose_check --service" in call for call in calls) == len(SET_SERVICES)
    journal = (copy.run_dir() / "journal.csv").read_text(encoding="utf-8")
    assert ",compose-check,end,ok" in journal and ",image-build,end,ok" in journal
    assert f"dev image: trader-assistant/{SERVICE}:dev {DEV_IMAGE_ID}" in result.stdout
