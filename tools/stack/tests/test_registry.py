"""The registry of the users of the dev stack (AC-I7-03, NC-I7-04)."""

import io
import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from devstack.cli import EXIT_BUSY, EXIT_ERROR, EXIT_OK, Application
from devstack.registry import ProcfsProbe, Registry, RegistryError, ServiceBusyError

STACK = Path(__file__).resolve().parent.parent
START_A = "100"
START_B = "200"


class FakeProbe:
    """Processes that run are set by the test: pid -> start marker."""

    def __init__(self) -> None:
        self.running: dict[int, str] = {}

    def start_marker(self, pid: int) -> str | None:
        return self.running.get(pid)


class FakeClock:
    def __init__(self) -> None:
        self.value = "2026-12-10T10:00:00+00:00"

    def now(self) -> str:
        return self.value


@pytest.fixture
def probe() -> FakeProbe:
    return FakeProbe()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def registry(tmp_path: Path, probe: FakeProbe, clock: FakeClock) -> Registry:
    probe.running = {11: START_A, 22: START_B}
    return Registry(tmp_path / "state" / "ta-dev", probe, clock)


def test_a_claim_records_agent_service_time_and_process(registry: Registry) -> None:
    registry.claim("alpha", 11, ["strategy-outcomes"])

    [entry] = registry.entries()

    assert (entry.agent, entry.service, entry.since, entry.pid) == (
        "alpha",
        "strategy-outcomes",
        "2026-12-10T10:00:00+00:00",
        11,
    )


def test_the_shared_infrastructure_and_observability_are_never_held(registry: Registry) -> None:
    registry.claim("alpha", 11, ["kafka", "postgres", "kafka-init", "grafana", "strategy-outcomes"])

    assert [entry.service for entry in registry.entries()] == ["strategy-outcomes"]


def test_a_service_held_by_another_running_agent_is_refused_naming_the_holder(registry: Registry) -> None:
    registry.claim("alpha", 11, ["strategy-outcomes"])

    with pytest.raises(ServiceBusyError, match=r"strategy-outcomes \(agent 'alpha', pid 11"):
        registry.claim("beta", 22, ["strategy-management", "strategy-outcomes"])


def test_a_refused_claim_records_nothing_of_the_second_agent(registry: Registry) -> None:
    registry.claim("alpha", 11, ["strategy-outcomes"])

    with pytest.raises(ServiceBusyError):
        registry.claim("beta", 22, ["strategy-management", "strategy-outcomes"])

    assert {entry.agent for entry in registry.entries()} == {"alpha"}


def test_the_same_agent_claims_its_service_again_and_keeps_the_first_time(
    registry: Registry, clock: FakeClock, probe: FakeProbe
) -> None:
    registry.claim("alpha", 11, ["strategy-outcomes"])
    clock.value = "2026-12-10T11:00:00+00:00"
    probe.running[12] = "300"

    registry.claim("alpha", 12, ["strategy-outcomes", "web"])

    assert {(entry.service, entry.since, entry.pid) for entry in registry.entries()} == {
        ("strategy-outcomes", "2026-12-10T10:00:00+00:00", 12),
        ("web", "2026-12-10T11:00:00+00:00", 12),
    }


def test_the_entry_of_an_agent_whose_process_ended_is_removed_and_its_service_is_free(
    registry: Registry, probe: FakeProbe
) -> None:
    registry.claim("alpha", 11, ["strategy-outcomes"])
    del probe.running[11]

    registry.claim("beta", 22, ["strategy-outcomes"])

    assert [(entry.agent, entry.service) for entry in registry.entries()] == [("beta", "strategy-outcomes")]


def test_a_reused_pid_is_not_taken_for_the_agent(registry: Registry, probe: FakeProbe) -> None:
    registry.claim("alpha", 11, ["web"])
    probe.running[11] = "999"

    assert registry.entries() == []


def test_prune_returns_the_removed_entries(registry: Registry, probe: FakeProbe) -> None:
    registry.claim("alpha", 11, ["web", "gateway"])
    registry.claim("beta", 22, ["market-data"])
    del probe.running[11]

    removed = registry.prune()

    assert {entry.service for entry in removed} == {"web", "gateway"}
    assert [entry.agent for entry in registry.entries()] == ["beta"]


def test_a_claim_of_a_process_that_does_not_run_is_refused(registry: Registry) -> None:
    with pytest.raises(RegistryError, match="does not run"):
        registry.claim("alpha", 99, ["web"])


def test_release_removes_only_the_entries_of_the_agent(registry: Registry) -> None:
    registry.claim("alpha", 11, ["web"])
    registry.claim("beta", 22, ["gateway"])

    registry.release("alpha")

    assert [entry.agent for entry in registry.entries()] == ["beta"]


def test_held_by_others_lists_running_agents_other_than_the_asking_one(registry: Registry) -> None:
    registry.claim("alpha", 11, ["web"])
    registry.claim("beta", 22, ["gateway"])

    assert [entry.agent for entry in registry.held_by_others("alpha")] == ["beta"]


def test_clear_removes_every_entry(registry: Registry) -> None:
    registry.claim("alpha", 11, ["web"])

    registry.clear()

    assert registry.entries() == []


def test_a_file_that_is_not_a_registry_is_refused(tmp_path: Path, probe: FakeProbe, clock: FakeClock) -> None:
    directory = tmp_path / "ta-dev"
    directory.mkdir()
    (directory / "registry.json").write_text("{not json", encoding="utf-8")

    with pytest.raises(RegistryError, match="not a registry file"):
        Registry(directory, probe, clock).entries()


def test_the_registry_directory_follows_the_environment() -> None:
    assert Application.registry_directory({"DEV_REGISTRY_DIR": "/x/y"}) == Path("/x/y")
    assert Application.registry_directory({"XDG_STATE_HOME": "/s"}) == Path("/s/ta-dev")
    assert Application.registry_directory({}) == Path.home() / ".local" / "state" / "ta-dev"


def test_the_probe_reads_the_start_time_parent_and_name_of_a_process(tmp_path: Path) -> None:
    for pid, name, parent, start in (
        (5, "claude", 1, "7000"),
        (6, "bash", 5, "7001"),
        (7, "make", 6, "7002"),
    ):
        directory = tmp_path / str(pid)
        directory.mkdir()
        (directory / "comm").write_text(f"{name}\n", encoding="utf-8")
        fields = ["S", str(parent)] + ["0"] * 17 + [start, "0"]
        (directory / "stat").write_text(f"{pid} ({name} x) " + " ".join(fields), encoding="utf-8")
    probe = ProcfsProbe(tmp_path)

    assert probe.start_marker(7) == "7002"
    assert probe.start_marker(8) is None
    assert probe.agent_ancestor(7, ["claude"]) == 5
    assert probe.agent_ancestor(7, ["nothing"]) is None


class Host:
    """The command line over a real registry directory; agents are real `sleep` processes."""

    def __init__(self, directory: Path) -> None:
        self.registry = Registry(directory, ProcfsProbe(), _Clock())
        self.processes: list[subprocess.Popen[bytes]] = []

    def start_agent(self) -> int:
        process = subprocess.Popen(["sleep", "60"])
        self.processes.append(process)
        return process.pid

    def end_agent(self, pid: int) -> None:
        for process in self.processes:
            if process.pid == pid:
                process.kill()
                process.wait()

    def run(self, *arguments: str) -> tuple[int, str, str]:
        stdout, stderr = io.StringIO(), io.StringIO()
        application = Application(
            io.StringIO(), stdout, stderr, Path("/nonexistent"), self.registry, ProcfsProbe()
        )
        code = application.run(["registry", *arguments])
        return code, stdout.getvalue(), stderr.getvalue()


class _Clock:
    def now(self) -> str:
        return "2026-12-10T10:00:00+00:00"


@pytest.fixture
def host(tmp_path: Path) -> Iterator[Host]:
    host = Host(tmp_path / "ta-dev")
    yield host
    for process in host.processes:
        process.kill()
        process.wait()


def test_the_second_agent_is_refused_with_a_non_zero_exit_naming_the_first(host: Host) -> None:
    first, second = host.start_agent(), host.start_agent()
    assert (
        host.run("claim", "--agent", "alpha", "--pid", str(first), "strategy-outcomes", "kafka")[0] == EXIT_OK
    )

    code, _, error = host.run("claim", "--agent", "beta", "--pid", str(second), "strategy-outcomes")

    assert code == EXIT_BUSY
    assert "agent 'alpha'" in error
    assert "strategy-outcomes" in error


def test_the_entry_of_the_ended_first_agent_is_removed_by_the_status_command(host: Host) -> None:
    first = host.start_agent()
    host.run("claim", "--agent", "alpha", "--pid", str(first), "strategy-outcomes")
    host.end_agent(first)

    code, out, error = host.run("status")

    assert code == EXIT_OK
    assert "no agent holds a service" in out
    assert "ended agent 'alpha'" in error


def test_the_status_lists_agent_service_and_time(host: Host) -> None:
    first = host.start_agent()
    host.run("claim", "--agent", "alpha", "--pid", str(first), "web")

    _, out, _ = host.run("status")

    assert f"dev registry: alpha, web, 2026-12-10T10:00:00+00:00, {first}" in out


def test_others_exits_busy_while_another_agent_holds_a_service(host: Host) -> None:
    first = host.start_agent()
    host.run("claim", "--agent", "alpha", "--pid", str(first), "web")

    assert host.run("others", "--agent", "alpha")[0] == EXIT_OK
    code, _, error = host.run("others", "--agent", "beta")

    assert code == EXIT_BUSY
    assert "held by agent 'alpha'" in error


def test_empty_tells_when_the_last_agent_has_left(host: Host) -> None:
    first, second = host.start_agent(), host.start_agent()
    host.run("claim", "--agent", "alpha", "--pid", str(first), "web")
    host.run("claim", "--agent", "beta", "--pid", str(second), "gateway")

    host.run("release", "--agent", "alpha")
    assert host.run("empty")[0] == EXIT_ERROR
    host.run("release", "--agent", "beta")

    assert host.run("empty")[0] == EXIT_OK


def test_empty_counts_an_ended_agent_as_gone(host: Host) -> None:
    first = host.start_agent()
    host.run("claim", "--agent", "alpha", "--pid", str(first), "web")
    host.end_agent(first)

    assert host.run("empty")[0] == EXIT_OK


def test_a_claim_without_a_known_agent_process_is_refused(host: Host) -> None:
    code, _, error = host.run("claim", "--agent", "alpha", "web")

    assert code == EXIT_ERROR
    assert "AGENT_PID" in error


def recipe(target: str) -> str:
    """The text of the recipe of a target of dev-stack.mk, up to the next blank line."""
    text = (STACK / "dev-stack.mk").read_text(encoding="utf-8")
    start = text.index(f"\n{target}:") + 1
    return text[start : text.index("\n\n", start)]


def test_dev_up_claims_the_started_services_before_it_builds() -> None:
    text = recipe("dev-up")

    assert text.index("$(DEV_CLAIM) $$started") < text.index("prebuild.sh")
    assert text.index("$(DEV_CLAIM) $$started") < text.index("$(DEV_COMPOSE) build")


def test_dev_apply_claims_its_service_before_the_apply() -> None:
    text = recipe("dev-apply")

    assert text.index("$(DEV_CLAIM) '$(SERVICE)'") < text.index("apply.sh")


def test_dev_status_lists_the_registry() -> None:
    assert "$(DEV_REGISTRY) status" in recipe("dev-status")


def test_dev_down_is_refused_while_others_hold_services_and_clears_the_registry() -> None:
    text = recipe("dev-down")

    assert text.index("$(DEV_REGISTRY) others") < text.index("down --remove-orphans")
    assert text.index("down --remove-orphans") < text.index("$(DEV_REGISTRY) clear")


def test_dev_leave_releases_then_runs_dev_down_when_the_registry_is_empty() -> None:
    text = recipe("dev-leave")

    assert (
        text.index("$(DEV_REGISTRY) release")
        < text.index("$(DEV_REGISTRY) empty")
        < text.index("$(MAKE) --no-print-directory dev-down")
    )


def test_the_agent_defaults_to_the_name_of_the_working_directory() -> None:
    assert "\nAGENT ?= $(notdir $(CURDIR))\n" in (STACK / "dev-stack.mk").read_text(encoding="utf-8")


def test_the_command_runs_as_a_script(tmp_path: Path) -> None:
    result = subprocess.run(
        [str(STACK / "dev-stack"), "registry", "status"],
        capture_output=True,
        text=True,
        env={**os.environ, "DEV_REGISTRY_DIR": str(tmp_path / "r")},
        check=False,
    )

    assert result.returncode == 0
    assert "no agent holds a service" in result.stdout
