"""The start of the whole stack: AC-I2-01 and the iteration 1 check AC-I1-01.

The runner started the stack with `make clean`, `make secrets` and `make up` (sets/system/ops.sh, `set_start`)
and recorded the operations, the start events and the container states (facts/).
"""

from __future__ import annotations

import pytest

from acceptance.hostfacts import HostFacts
from acceptance.jsontypes import JsonObject
from acceptance.stackfacts import StartupTimeline

UP_TIMEOUT_S = 300
# AC-I1-01 (acceptance.md of iteration 1, package 1.0.0): the five containers of that stack within 180 s.
ITERATION_1_READY_S = 180
NANOSECONDS_PER_MILLISECOND = 1_000_000
NANOSECONDS_PER_SECOND = 1_000_000_000
LONG_RUNNING = (
    "postgres",
    "redis",
    "rabbitmq",
    "kafka",
    "market-data",
    "strategy-execution",
    "strategy-management",
    "strategy-management-worker",
    "strategy-outcomes",
    "strategy-outcomes-worker",
    "gateway",
    "web",
    "prometheus",
    "loki",
    "alloy",
    "grafana",
)
ONE_SHOT = ("kafka-init", "rabbitmq-init")
START_AFTER = {
    "alloy": ("loki",),
    "kafka-init": ("kafka",),
    "rabbitmq-init": ("rabbitmq",),
    "market-data": ("postgres", "kafka-init"),
    "strategy-outcomes": ("postgres", "kafka-init"),
    "strategy-outcomes-worker": ("postgres", "kafka-init"),
    "strategy-management": ("postgres", "rabbitmq-init", "kafka-init"),
    "strategy-management-worker": ("postgres", "rabbitmq-init", "kafka-init"),
    "strategy-execution": ("kafka-init", "rabbitmq-init", "market-data"),
    "gateway": ("redis", "kafka-init", "market-data"),
    "web": ("gateway",),
    "grafana": ("prometheus", "loki"),
}
# AC-I1-01 (iteration 1): the five containers of that stack and their start order.
ITERATION_1_SERVICES = ("kafka", "market-data", "strategy-execution", "gateway", "web")
ITERATION_1_START_AFTER = {
    "kafka-init": ("kafka",),
    "market-data": ("kafka-init",),
    "strategy-execution": ("kafka-init", "market-data"),
    "gateway": ("kafka-init", "market-data"),
    "web": ("gateway",),
}


class StartFacts:
    """The recorded start of the stack: `make up`, the container states afterwards and the start events."""

    def __init__(self, facts: HostFacts) -> None:
        """Read the facts of the start."""
        self._facts = facts
        self.states: dict[str, JsonObject] = {
            str(entry["Service"]): entry for entry in facts.json_lines("up-ps.json")
        }
        self.timeline = StartupTimeline(facts.json_lines("up-events.jsonl"))

    def assert_up_within(self, limit_s: int) -> None:
        """`make clean` and `make up` exited 0, `make up` within the limit."""
        assert self._facts.operation("clean").exit_code == 0, "make clean failed"
        up = self._facts.operation("up")
        assert up.exit_code == 0, f"make up exited with {up.exit_code}"
        assert up.seconds <= limit_s, f"make up took {up.seconds:.0f} s"

    def assert_healthy(self, services: tuple[str, ...]) -> None:
        """Every named long-running container runs and is healthy."""
        for service in services:
            assert service in self.states, f"{service} is missing: {sorted(self.states)}"
            state = self.states[service]
            assert state["State"] == "running" and state["Health"] == "healthy", state

    def assert_exited_zero(self, services: tuple[str, ...]) -> None:
        """Every named one-shot container exited 0."""
        for service in services:
            state = self.states[service]
            assert state["State"] == "exited" and state["ExitCode"] == 0, state

    def assert_ready_within(self, services: tuple[str, ...], limit_s: int) -> None:
        """Each named container was ready (healthy, or a one-shot job exited 0) within limit_s of the start of
        `make up`, by the start events recorded live."""
        up_started_ns = self._facts.operation("up").started_epoch_ms * NANOSECONDS_PER_MILLISECOND
        for service in services:
            ready = self.timeline.ready_time(service)
            assert ready is not None, f"{service} never became ready during make up"
            after_s = (ready - up_started_ns) / NANOSECONDS_PER_SECOND
            assert after_s <= limit_s, f"{service} was ready {after_s:.0f} s after make up started"

    def assert_start_order(self, order: dict[str, tuple[str, ...]]) -> None:
        """Each container started after each of its dependencies became ready."""
        for service, dependencies in order.items():
            started = self.timeline.first_start(service)
            assert started is not None, f"no start event of {service}"
            for dependency in dependencies:
                ready = self.timeline.ready_time(dependency)
                assert ready is not None, f"{dependency} never became ready"
                assert started >= ready, (
                    f"{service} started {(ready - started) / 1e6:.0f} ms before {dependency} was ready"
                )


@pytest.mark.kind("prod")
def test_AC_I2_01_clean_start_of_the_whole_stack(host_facts: HostFacts) -> None:
    """Clean start within 300 s: 16 containers healthy, both init containers exited 0, start order kept."""
    start = StartFacts(host_facts)
    start.assert_up_within(UP_TIMEOUT_S)
    start.assert_healthy(LONG_RUNNING)
    start.assert_exited_zero(ONE_SHOT)
    start.assert_start_order(START_AFTER)


@pytest.mark.kind("prod")
def test_AC_I1_01_iteration_1_containers_start_in_order(host_facts: HostFacts) -> None:
    """`make up` exits 0; the iteration 1 containers healthy within 180 s, kafka-init exits 0, in order."""
    start = StartFacts(host_facts)
    start.assert_up_within(UP_TIMEOUT_S)
    start.assert_ready_within((*ITERATION_1_SERVICES, "kafka-init"), ITERATION_1_READY_S)
    start.assert_healthy(ITERATION_1_SERVICES)
    start.assert_exited_zero(("kafka-init",))
    start.assert_start_order(ITERATION_1_START_AFTER)
