"""Checks that judge the facts the orchestrator collected from the stack: AC-I1-01, 07, 08, 09, 10."""

from __future__ import annotations

import re

from acceptance.contracts import ValidationLedger
from acceptance.hostfacts import HostFacts
from acceptance.stackfacts import MeasureTable, ProcessList, StackInspection, StartupTimeline

UP_TIMEOUT_S = 180
HEALTHY_SERVICES = ("kafka", "market-data", "strategy-execution", "gateway", "web")
ONE_SHOT_SERVICE = "kafka-init"
START_AFTER = {
    "kafka-init": ("kafka",),
    "market-data": ("kafka", "kafka-init"),
    "strategy-execution": ("kafka", "kafka-init", "market-data"),
    "gateway": ("kafka", "kafka-init", "market-data"),
    "web": ("gateway",),
}
PUBLISHING_SERVICE = "web"
LOOPBACK = "127.0.0.1"
# docs/design.md, table "Containers": memory limit in MiB and CPU limit.
LIMITS = {
    "kafka": (640, 1.0),
    "kafka-init": (256, 0.5),
    "market-data": (96, 0.5),
    "strategy-execution": (768, 1.0),
    "gateway": (256, 0.5),
    "web": (48, 0.25),
}
EXPECTED_VALIDATED_SOURCES = (
    "kafka:market.candles.v1",
    "kafka:strategy.events.v1",
    "ws:browser-received",
    "ws:browser-sent",
    "rest:browser",
    "rest:web",
)


def test_AC_I1_01(host_facts: HostFacts) -> None:
    """make up from a clean state: exit 0 within 180 s, containers healthy, start order respects health."""
    assert host_facts.operation("clean").exit_code == 0, "make clean failed"
    up = host_facts.operation("up")
    assert up.exit_code == 0, f"make up exited with {up.exit_code}"
    assert up.seconds <= UP_TIMEOUT_S, f"make up took {up.seconds:.0f} s"
    states = {entry["Service"]: entry for entry in host_facts.json_lines("up-ps.json")}
    for service in HEALTHY_SERVICES:
        assert states[service]["State"] == "running" and states[service]["Health"] == "healthy", states[
            service
        ]
    assert states[ONE_SHOT_SERVICE]["State"] == "exited" and states[ONE_SHOT_SERVICE]["ExitCode"] == 0
    timeline = StartupTimeline(host_facts.json_lines("up-events.jsonl"))
    for service, dependencies in START_AFTER.items():
        started = timeline.first_start(service)
        assert started is not None, f"no start event of {service}"
        for dependency in dependencies:
            ready = timeline.ready_time(dependency)
            assert ready is not None, f"{dependency} never became ready"
            assert started >= ready, (
                f"{service} started {(ready - started) / 1e6:.0f} ms before {dependency} was ready"
            )


def test_AC_I1_07(host_facts: HostFacts, ledger: ValidationLedger) -> None:
    """Every Kafka message, WebSocket frame and REST response observed validated; validate.py exits 0."""
    contracts = host_facts.operation("contracts")
    assert contracts.exit_code == 0, f"make contracts exited with {contracts.exit_code}"
    summary = ledger.summary()
    assert not summary.invalid, f"{len(summary.invalid)} invalid payloads, first: {summary.invalid[0]}"
    for source in EXPECTED_VALIDATED_SOURCES:
        observed = sum(count for name, count in summary.valid_by_source.items() if name.startswith(source))
        assert observed > 0, f"no validated payloads from {source}: {dict(summary.valid_by_source)}"


def test_AC_I1_08(host_facts: HostFacts) -> None:
    """Only web publishes a port, on 127.0.0.1; no root process; no secrets; no Docker socket."""
    inspection = StackInspection(host_facts.json("inspect.json"))
    assert set(inspection.containers) == set(HEALTHY_SERVICES) | {ONE_SHOT_SERVICE}, sorted(
        inspection.containers
    )
    for service, container in inspection.containers.items():
        published = container.published_ports
        if service == PUBLISHING_SERVICE:
            assert published, "web publishes no port"
            assert all(host_ip == LOOPBACK for host_ip, _ in published), published
        else:
            assert not published, f"{service} publishes {published}"
        assert not container.mounts_docker_socket, f"{service} mounts the Docker socket"
        if container.running:
            processes = ProcessList(host_facts.text(f"top-{service}.txt")).rows
            assert processes, f"no process list of {service}"
            assert all(row.uid != 0 for row in processes), f"{service} runs a root process: {processes}"
            assert any(row.pid == container.main_process_id for row in processes), (
                f"{service}: main process not listed"
            )
        else:
            assert re.match(r"^[1-9][0-9]*(:|$)", container.configured_user), (
                f"{service}: user {container.configured_user!r}"
            )
    resolved = host_facts.text("compose-config.json")
    assert "docker.sock" not in resolved, "the resolved compose file refers to the Docker socket"
    assert host_facts.operation("secrets").exit_code == 0, "the secret scan found something"
    assert host_facts.operation("secrets-canary").exit_code != 0, (
        "the secret scanner does not detect a planted secret"
    )


def test_AC_I1_09(host_facts: HostFacts) -> None:
    """make measure after 5 minutes: limits equal design.md, memory within limits, table saved."""
    assert host_facts.operation("measure").exit_code == 0, "make measure failed"
    uptime = dict(re.findall(r"(\w+)=(\d+)", host_facts.text("uptime-at-measure.txt")))
    assert int(uptime["uptime_s"]) >= int(uptime["min_uptime_s"]), uptime
    inspection = StackInspection(host_facts.json("inspect-measure.json"))
    table = MeasureTable(host_facts.text("measure.md"))
    for service, (memory_mib, cpus) in LIMITS.items():
        container = inspection.containers[service]
        assert container.memory_limit_mib == memory_mib, (
            f"{service}: memory limit {container.memory_limit_mib} MiB"
        )
        assert container.cpu_limit == cpus, f"{service}: cpu limit {container.cpu_limit}"
        row = table.row_for(service)
        assert row is not None, f"{service} is missing in the measure table"
        assert (row.memory_limit_mib, row.cpu_limit) == (memory_mib, cpus), row
        if row.memory_max_mib is not None:
            assert row.memory_max_mib <= memory_mib, (
                f"{service} used {row.memory_max_mib} MiB of {memory_mib} MiB"
            )
        assert not container.document["State"]["OOMKilled"], f"{service} was killed for memory"


def test_AC_I1_10(host_facts: HostFacts) -> None:
    """make lint exits 0 and includes tools/check-boundaries."""
    lint = host_facts.operation("lint")
    assert lint.exit_code == 0, f"make lint exited with {lint.exit_code}; see lint.log"
    assert "boundaries" in host_facts.text("lint.log"), "check-boundaries did not run as part of make lint"
