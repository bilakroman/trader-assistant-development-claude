"""Repository and infrastructure checks of iteration 3: AC-I3-01, 16, 18, 20."""

from __future__ import annotations

import json
import os
import re

import pytest

from acceptance.contracts import ValidationLedger
from acceptance.hostfacts import HostFacts
from acceptance.jsontypes import JsonObject
from acceptance.portplan import PortPlan
from acceptance.stackfacts import ProcessList, StackInspection

LOOPBACK = "127.0.0.1"
IMPORT_SERVICE = "market-data-import"
EXPECTED_VALIDATED_SOURCES = (
    "kafka:market.candles.v1",
    "ws:browser-received",
    "rest:browser",
    "rest:web",
    "rest:market-data-internal",
)
TEST_PORT_OFFSET = 10000
WORKING_PORTS = {
    "web": 8080,
    "grafana": 3000,
    "alloy": 12201,
    "rabbitmq": 15672,
    "prometheus": 9090,
    "postgres": 5432,
    "redis": 6379,
    "kafka": 9094,
}


def test_AC_I3_01(host_facts: HostFacts) -> None:
    """A test project never touches the working project; test ports are working ports + 10000."""
    init = json.loads(host_facts.text("test-init-exit.json"))
    assert init == {"kafka-init": 0, "rabbitmq-init": 0}, f"init containers of the test project: {init}"
    before, after = host_facts.text("work-volumes-before.txt"), host_facts.text("work-volumes-after-test.txt")
    assert before.strip() and before == after, (
        f"the volumes of the working project changed:\n{before}\n--- after ---\n{after}"
    )
    working = json.loads(host_facts.text("work-up-init-exit.json"))
    assert working == {"kafka-init": 0}, f"a later make up of the working project: {working}"
    assert host_facts.operation("work-up").exit_code == 0, (
        "make up of the working project did not reach ready"
    )
    plan = PortPlan.from_environment()
    for service, port in plan.by_service.items():
        assert int(port) == WORKING_PORTS[service] + TEST_PORT_OFFSET, (
            f"{service}: {port} against {WORKING_PORTS[service]}"
        )
    inspection = StackInspection(host_facts.json("inspect-replay.json"))
    for service, container in inspection.containers.items():
        assert all(host_ip == LOOPBACK for host_ip, _ in container.published_ports), (
            f"{service}: {container.published_ports}"
        )
    if os.environ.get("ACCEPTANCE_SKIP_CLEAN_TEST") == "1":
        pytest.skip("make clean-test was not run: other agents' ta-test projects would be removed")
    assert host_facts.operation("clean-test").exit_code == 0, "make clean-test failed"
    left = host_facts.text("after-clean-test.txt").splitlines()
    assert not [line for line in left if line.startswith("ta-test")], f"ta-test objects remain: {left}"
    assert host_facts.text("other-before-clean-test.txt") == host_facts.text("other-after-clean-test.txt"), (
        "make clean-test removed objects of other projects"
    )


def test_AC_I3_16(host_facts: HostFacts, ledger: ValidationLedger) -> None:
    """Contracts validate; everything observed in AC-I3-04..14 validated; the earlier examples still do."""
    contracts = host_facts.operation("contracts")
    assert contracts.exit_code == 0, f"make contracts exited with {contracts.exit_code}"
    summary = ledger.summary()
    assert not summary.invalid, f"{len(summary.invalid)} invalid payloads, first: {summary.invalid[0]}"
    for source in EXPECTED_VALIDATED_SOURCES:
        observed = sum(count for name, count in summary.valid_by_source.items() if name.startswith(source))
        assert observed > 0, f"no validated payloads from {source}: {dict(summary.valid_by_source)}"


def test_AC_I3_18(host_facts: HostFacts) -> None:
    """compose-check, audit, ports, users; the import container is read-only, non-root, PostgreSQL only."""
    for name in ("compose-check", "audit"):
        assert host_facts.operation(name).exit_code == 0, (
            f"{name} exited {host_facts.operation(name).exit_code}"
        )
    plan = PortPlan.from_environment()
    inspection = StackInspection(host_facts.json("inspect-replay.json"))
    for service, container in inspection.containers.items():
        published = {port for _, port in container.published_ports}
        assert published == plan.ports_of(service), (
            f"{service} publishes {published}, expected {plan.ports_of(service)}"
        )
        assert all(host_ip == LOOPBACK for host_ip, _ in container.published_ports), (
            f"{service}: {container.published_ports}"
        )
        assert not container.mounts_docker_socket, f"{service} mounts the Docker socket"
        if container.running:
            processes = ProcessList(host_facts.text(f"top-{service}.txt")).rows
            assert processes, f"no process list of {service}"
            assert all(row.uid != 0 for row in processes), f"{service} runs a root process: {processes}"
        else:
            assert re.match(r"^[1-9][0-9]*(:|$)", container.configured_user), (
                f"{service}: user {container.configured_user!r}"
            )
    assert "docker.sock" not in host_facts.text("compose-config.json"), (
        "the compose file refers to the Docker socket"
    )
    config: JsonObject = host_facts.json("compose-config-tools.json")
    importer: JsonObject = config["services"][IMPORT_SERVICE]
    mounts = [v for v in importer.get("volumes", []) if v.get("target") == "/data/histdata"]
    assert mounts and all(v.get("read_only") is True for v in mounts), (
        f"the data directory is not mounted read-only: {mounts}"
    )
    assert re.match(r"^[1-9][0-9]*(:|$)", str(importer.get("user", ""))), (
        f"the import container user is {importer.get('user')!r}"
    )
    assert set(importer.get("networks", {})) == {"backend"}, (
        f"networks of the import container: {importer.get('networks')}"
    )
    assert set(importer.get("depends_on", {})) <= {"postgres"}, (
        f"the import container depends on {importer.get('depends_on')}"
    )
    assert not importer.get("ports"), f"the import container publishes {importer.get('ports')}"
    isolation = host_facts.text("db-isolation.log")
    assert "own-database-ok" in isolation and re.search(
        r"strategy_outcomes-denied: .*(denied|FATAL)", isolation, re.IGNORECASE
    ), f"market-data database isolation:\n{isolation}"


def test_AC_I3_20(host_facts: HostFacts) -> None:
    """make lint with the stack stopped exits 0, boundary check included."""
    lint = host_facts.operation("lint")
    assert lint.exit_code == 0, f"make lint exited {lint.exit_code}:\n{host_facts.text('lint.log')[-1500:]}"
