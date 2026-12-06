"""What the whole run observed and the security of the replay stack: AC-I3-16, AC-I3-18, AC-I1-07.

Moved from the iteration 3 suite (checks/test_i3_infra.py, checks/test_stack.py). `make audit` (part of
AC-I3-18) is the gate step `make audit` (AC-I4-01), not part of a set (docs/design-i4.md, "Where the existing
checks go").
"""

from __future__ import annotations

import re

import pytest

from acceptance.bridge import HostBridge
from acceptance.contracts import ValidationLedger
from acceptance.hostfacts import HostFacts
from acceptance.jsontypes import JsonObject
from acceptance.portplan import PortPlan
from acceptance.stackfacts import ProcessList, StackInspection

BRIDGE_TIMEOUT_S = 600.0
LOOPBACK = "127.0.0.1"
IMPORT_SERVICE = "market-data-import"
I3_SOURCES = (
    "kafka:market.candles.v1",
    "ws:browser-received",
    "rest:browser",
    "rest:web",
    "rest:market-data-internal",
)
I1_SOURCES = (
    "kafka:market.candles.v1",
    "kafka:strategy.events.v1",
    "ws:browser-received",
    "ws:browser-sent",
    "rest:browser",
    "rest:web",
)


def _assert_all_valid(ledger: ValidationLedger, sources: tuple[str, ...]) -> None:
    summary = ledger.summary()
    assert not summary.invalid, f"{len(summary.invalid)} invalid payloads, first: {summary.invalid[0]}"
    for source in sources:
        observed = sum(count for name, count in summary.valid_by_source.items() if name.startswith(source))
        assert observed > 0, f"no validated payloads from {source}: {dict(summary.valid_by_source)}"


@pytest.mark.kind("prod")
def test_AC_I3_18_compose_check_ports_users_and_the_import_container(
    host_facts: HostFacts, bridge: HostBridge
) -> None:
    """compose-check, ports, users; the import container read-only, non-root, PostgreSQL only; isolation."""
    bridge.perform("compose-check", BRIDGE_TIMEOUT_S)
    bridge.perform("inspect", BRIDGE_TIMEOUT_S, {"SUFFIX": "replay"})
    bridge.perform("db-isolation", BRIDGE_TIMEOUT_S)
    assert host_facts.operation("compose-check").exit_code == 0, (
        f"compose-check exited {host_facts.operation('compose-check').exit_code}"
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


@pytest.mark.kind("prod")
def test_AC_I3_16_contracts_and_everything_observed(
    host_facts: HostFacts, ledger: ValidationLedger, bridge: HostBridge
) -> None:
    """Contracts validate; everything observed validated; the earlier examples still do (validate.py)."""
    bridge.perform("contracts", BRIDGE_TIMEOUT_S)
    contracts = host_facts.operation("contracts")
    assert contracts.exit_code == 0, f"make contracts exited with {contracts.exit_code}"
    _assert_all_valid(ledger, I3_SOURCES)


@pytest.mark.kind("prod")
def test_AC_I1_07_every_payload_of_the_run_validates(host_facts: HostFacts, ledger: ValidationLedger) -> None:
    """Every Kafka message, WebSocket frame and REST response observed by the system set validated."""
    contracts = host_facts.operation("contracts")
    assert contracts.exit_code == 0, f"make contracts exited with {contracts.exit_code}"
    _assert_all_valid(ledger, I1_SOURCES)
