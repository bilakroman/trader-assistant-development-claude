"""The port plan and the preflight of `make dev-up`."""

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest

from devstack.cli import EXIT_ERROR, EXIT_MEMORY, EXIT_OK, Application
from devstack.ports import EPHEMERAL_PORT_START, HostPort, PortPlan, PortPlanError
from devstack.preflight import DEV_LOG_DRIVER, MIB, ComposeSelection, MemInfo, MemoryBudget, PreflightError
from devstack.registry import ProcfsProbe, Registry, SystemClock
from devstack.restart import RestartPlan

STACK = Path(__file__).resolve().parent.parent
# The commands under test here never touch the registry; this one points at a directory that is never created.
NO_REGISTRY = (Registry(Path("/nonexistent/registry"), ProcfsProbe(), SystemClock()), ProcfsProbe())


def make_variable(file_name: str, name: str) -> str:
    """The value of `NAME :=` or `NAME ?=` in a make file of tools/stack, joined over continuation lines."""
    text = (STACK / file_name).read_text(encoding="utf-8").replace("\\\n", " ")
    match = re.search(rf"^{name} [:?]= (.*)$", text, re.MULTILINE)
    assert match, f"{name} not in {file_name}"
    return match.group(1).strip()


def project_ports() -> list[HostPort]:
    return [HostPort.parse(entry) for entry in make_variable("test-stack.mk", "HOST_PORT_DEFAULTS").split()]


def test_the_dev_port_plan_of_the_make_files_is_valid() -> None:
    ports = project_ports()
    dev_offset = int(make_variable("dev-stack.mk", "DEV_PORT_OFFSET"))
    test_offset = int(make_variable("test-stack.mk", "TEST_PORT_OFFSET"))

    assignments = dict(item.split("=") for item in PortPlan(ports, dev_offset, test_offset).assignments())

    assert dev_offset == 7500
    assert assignments["WEB_PORT"] == "15580"
    assert assignments["RABBITMQ_UI_PORT"] == "23172"
    dev_ports = {int(port) for port in assignments.values()}
    working = {port.working_port for port in ports}
    test = {port.working_port + test_offset for port in ports}
    assert len(dev_ports) == len(ports)
    assert all(port < EPHEMERAL_PORT_START for port in dev_ports)
    assert not dev_ports & (working | test)


@pytest.mark.parametrize("offset", [0, 10000])
def test_the_dev_offset_differs_from_0_and_the_test_offset(offset: int) -> None:
    with pytest.raises(PortPlanError, match="must differ"):
        PortPlan([HostPort("WEB_PORT", 8080)], offset, 10000)


def test_a_dev_port_in_the_ephemeral_range_is_refused() -> None:
    with pytest.raises(PortPlanError, match="not below 32768"):
        PortPlan([HostPort("RABBITMQ_UI_PORT", 25672)], 7500, 10000)


def test_a_dev_port_equal_to_a_working_or_test_port_is_refused() -> None:
    with pytest.raises(PortPlanError, match="equals a working or a test port"):
        PortPlan([HostPort("A", 1000), HostPort("B", 3500)], 2500, 10000)


@pytest.mark.parametrize("entry", ["WEB_PORT", "WEB_PORT:", ":8080", "WEB_PORT:80x"])
def test_a_malformed_port_entry_is_refused(entry: str) -> None:
    with pytest.raises(PortPlanError, match="malformed"):
        HostPort.parse(entry)


def config(
    tmp_path: Path, limits: dict[str, int | None], secrets: dict[str, list[str]] | None = None
) -> dict[str, Any]:
    services: dict[str, Any] = {}
    for name, limit in limits.items():
        body: dict[str, Any] = {
            "secrets": [{"source": source} for source in (secrets or {}).get(name, [])],
            "logging": {"driver": "local"},
        }
        if limit is not None:
            body["mem_limit"] = str(limit * MIB)
        services[name] = body
    all_secrets = {source for sources in (secrets or {}).values() for source in sources}
    return {"services": services, "secrets": {name: {"file": str(tmp_path / name)} for name in all_secrets}}


def meminfo(tmp_path: Path, available_mib: int) -> Path:
    path = tmp_path / "meminfo"
    path.write_text(f"MemTotal: 6000000 kB\nMemAvailable: {available_mib * 1024} kB\n", encoding="utf-8")
    return path


def run_preflight(document: dict[str, Any], meminfo_path: Path, *options: str) -> tuple[int, str, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    application = Application(io.StringIO(json.dumps(document)), stdout, stderr, meminfo_path, *NO_REGISTRY)
    code = application.run(["preflight", "--margin-mib", "500", *options])
    return code, stdout.getvalue(), stderr.getvalue()


def test_selection_sums_the_limits_of_every_service(tmp_path: Path) -> None:
    selection = ComposeSelection.from_config(config(tmp_path, {"postgres": 384, "kafka": 640, "web": 48}))

    assert selection.memory_limit_mib() == 1072
    assert selection.names() == ["kafka", "postgres", "web"]


def test_a_service_without_a_limit_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(PreflightError, match="'web' has no memory limit"):
        ComposeSelection.from_config(config(tmp_path, {"postgres": 384, "web": None}))


def test_a_configuration_without_services_is_an_error() -> None:
    with pytest.raises(PreflightError, match="no services"):
        ComposeSelection.from_config({"services": {}})


def test_missing_secret_files_are_only_those_of_the_selection(tmp_path: Path) -> None:
    (tmp_path / "present").write_text("x", encoding="utf-8")
    document = config(tmp_path, {"gateway": 192}, {"gateway": ["present", "app_account"]})
    document["secrets"]["unused"] = {"file": str(tmp_path / "unused")}

    missing = ComposeSelection.from_config(document).missing_secret_files()

    assert missing == [tmp_path / "app_account"]


def test_meminfo_reads_mem_available() -> None:
    assert MemInfo.parse("MemTotal: 1 kB\nMemAvailable:    4194304 kB\n").available_mib() == 4096


def test_meminfo_without_mem_available_is_an_error() -> None:
    with pytest.raises(PreflightError, match="MemAvailable"):
        MemInfo.parse("MemTotal: 1 kB\n")


def test_budget_fits_up_to_available_minus_margin(tmp_path: Path) -> None:
    budget = MemoryBudget(500)
    selection = ComposeSelection.from_config(config(tmp_path, {"a": 1000}))

    assert budget.fits(selection, MemInfo(1500))
    assert not budget.fits(selection, MemInfo(1499))


def test_a_negative_margin_is_refused() -> None:
    with pytest.raises(PreflightError, match="negative"):
        MemoryBudget(-1)


def test_preflight_prints_the_sum_and_mem_available_and_passes(tmp_path: Path) -> None:
    code, stdout, stderr = run_preflight(
        config(tmp_path, {"postgres": 384, "kafka": 640}), meminfo(tmp_path, 4000)
    )

    assert code == EXIT_OK, stderr
    assert "services: kafka, postgres" in stdout
    assert "sum of the memory limits 1024 MiB; MemAvailable 4000 MiB; margin 500 MiB" in stdout


def test_preflight_refuses_above_the_margin_with_exit_3(tmp_path: Path) -> None:
    code, stdout, stderr = run_preflight(config(tmp_path, {"kafka": 640}), meminfo(tmp_path, 1000))

    assert code == EXIT_MEMORY
    assert "sum of the memory limits 640 MiB; MemAvailable 1000 MiB" in stdout
    assert "not started (FORCE=1 starts anyway)" in stderr


def test_preflight_with_force_starts_above_the_margin(tmp_path: Path) -> None:
    code, _, stderr = run_preflight(config(tmp_path, {"kafka": 640}), meminfo(tmp_path, 1000), "--force")

    assert code == EXIT_OK
    assert "starting anyway (FORCE=1)" in stderr


def test_a_selection_without_services_keeps_the_others(tmp_path: Path) -> None:
    selection = ComposeSelection.from_config(config(tmp_path, {"kafka": 640, "web": 48}))

    rest = selection.without(["kafka", "unknown"])

    assert rest.names() == ["web"]
    assert rest.memory_limit_mib() == 48


def test_budget_fits_when_nothing_is_requested_below_the_margin(tmp_path: Path) -> None:
    selection = ComposeSelection.from_config(config(tmp_path, {"a": 1000}))

    assert MemoryBudget(500).fits(selection.without(["a"]), MemInfo(100))


def test_preflight_does_not_count_the_running_services(tmp_path: Path) -> None:
    document = config(tmp_path, {"kafka": 640, "market-data": 256})

    code, stdout, stderr = run_preflight(document, meminfo(tmp_path, 800), "--running", "kafka\nweb")

    assert code == EXIT_OK, stderr
    assert "services: kafka, market-data" in stdout
    assert "already running, not counted: kafka\n" in stdout
    assert "sum of the memory limits 256 MiB; MemAvailable 800 MiB" in stdout


def test_preflight_counts_what_does_not_run_yet(tmp_path: Path) -> None:
    document = config(tmp_path, {"kafka": 640, "market-data": 256})

    code, _, _ = run_preflight(document, meminfo(tmp_path, 800), "--running", "market-data")

    assert code == EXIT_MEMORY


def test_preflight_checks_the_secrets_of_running_services_too(tmp_path: Path) -> None:
    document = config(tmp_path, {"gateway": 192}, {"gateway": ["app_account"]})

    code, _, stderr = run_preflight(document, meminfo(tmp_path, 4000), "--running", "gateway")

    assert code == EXIT_ERROR
    assert "app_account" in stderr


def test_the_named_services_with_a_container_are_recreated_and_no_dependency_is() -> None:
    plan = RestartPlan(["kafka", "market-data", "gateway"])

    assert plan.recreated(["web", "market-data", "gateway"]) == ["gateway", "market-data"]


def test_a_shared_service_is_never_recreated() -> None:
    assert RestartPlan(["kafka", "postgres"]).recreated(["kafka", "postgres"]) == []


def test_nothing_is_recreated_without_named_services() -> None:
    assert RestartPlan(["market-data"]).recreated([]) == []


@pytest.mark.parametrize(("named", "expected"), [(["market-data", "web"], "market-data\n"), ([], "\n")])
def test_restart_command_prints_the_services_to_recreate(named: list[str], expected: str) -> None:
    stdout = io.StringIO()
    application = Application(io.StringIO(), stdout, io.StringIO(), Path("/nonexistent"), *NO_REGISTRY)

    code = application.run(["restart", "--existing", "kafka\nmarket-data", *named])

    assert code == EXIT_OK
    assert stdout.getvalue() == expected


def test_preflight_names_a_missing_application_account(tmp_path: Path) -> None:
    document = config(tmp_path, {"gateway": 192}, {"gateway": ["app_account"]})

    code, _, stderr = run_preflight(document, meminfo(tmp_path, 4000))

    assert code == EXIT_ERROR
    assert "app_account" in stderr
    assert "make dev-set-password" in stderr


def test_preflight_reports_malformed_json(tmp_path: Path) -> None:
    stderr = io.StringIO()
    application = Application(io.StringIO("{"), io.StringIO(), stderr, meminfo(tmp_path, 4000), *NO_REGISTRY)

    assert application.run(["preflight", "--margin-mib", "500"]) == EXIT_ERROR
    assert stderr.getvalue().startswith("dev-stack:")


def test_ports_command_prints_the_assignments() -> None:
    stdout = io.StringIO()
    application = Application(io.StringIO(), stdout, io.StringIO(), Path("/nonexistent"), *NO_REGISTRY)

    code = application.run(
        ["ports", "--offset", "7500", "--test-offset", "10000", "WEB_PORT:8080", "GELF_PORT:12201"]
    )

    assert code == EXIT_OK
    assert stdout.getvalue() == "WEB_PORT=15580 GELF_PORT=19701\n"


def test_ports_command_reports_a_refused_plan() -> None:
    stderr = io.StringIO()
    application = Application(io.StringIO(), io.StringIO(), stderr, Path("/nonexistent"), *NO_REGISTRY)

    assert (
        application.run(["ports", "--offset", "10000", "--test-offset", "10000", "WEB_PORT:8080"])
        == EXIT_ERROR
    )
    assert "must differ" in stderr.getvalue()


def test_services_command_prints_the_names_of_the_configuration(tmp_path: Path) -> None:
    stdout = io.StringIO()
    document = config(tmp_path, {"web": 48, "gateway": 192, "kafka": 640})
    application = Application(
        io.StringIO(json.dumps(document)), stdout, io.StringIO(), Path("/nonexistent"), *NO_REGISTRY
    )

    assert application.run(["services"]) == EXIT_OK
    assert stdout.getvalue() == "gateway\nkafka\nweb\n"


def test_services_command_reports_a_configuration_without_services() -> None:
    stderr = io.StringIO()
    application = Application(
        io.StringIO('{"services": {}}'), io.StringIO(), stderr, Path("/nonexistent"), *NO_REGISTRY
    )

    assert application.run(["services"]) == EXIT_ERROR
    assert "no services" in stderr.getvalue()


def test_preflight_names_a_service_that_would_log_through_gelf(tmp_path: Path) -> None:
    document = config(tmp_path, {"postgres": 384, "kafka": 640})
    document["services"]["kafka"]["logging"] = {"driver": "gelf", "options": {"gelf-address": "udp://x:1"}}
    del document["services"]["postgres"]["logging"]

    code, _, stderr = run_preflight(document, meminfo(tmp_path, 4000))

    assert code == EXIT_ERROR
    assert "log driver of kafka, postgres is not 'local'" in stderr


def test_a_selection_with_the_local_driver_everywhere_has_no_service_without_it(tmp_path: Path) -> None:
    selection = ComposeSelection.from_config(config(tmp_path, {"postgres": 384, "market-data": 128}))

    assert selection.services_without_log_driver(DEV_LOG_DRIVER) == []
