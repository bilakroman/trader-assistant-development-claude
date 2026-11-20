"""The "Containers" table of docs/design.md as data, plus the network layout."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

BACKEND = "backend"
FRONTEND = "frontend"
OBSERVABILITY = "observability"
LOOPBACK = "127.0.0.1"
MIB = 1024 * 1024


@dataclass(frozen=True)
class ContainerSpec:
    """Limits, networks and published ports one container must have."""

    memory_mib: int
    cpus: float
    networks: frozenset[str]
    published: frozenset[tuple[int, int]] = frozenset()
    one_shot: bool = False

    @property
    def memory_bytes(self) -> int:
        """Memory limit in bytes, as Compose renders it."""
        return self.memory_mib * MIB


def _spec(
    memory_mib: int,
    cpus: float,
    networks: tuple[str, ...] = (BACKEND,),
    published: tuple[tuple[int, int], ...] = (),
    one_shot: bool = False,
) -> ContainerSpec:
    return ContainerSpec(memory_mib, cpus, frozenset(networks), frozenset(published), one_shot)


class ContainersTable:
    """Specification of every container, by service name."""

    # Services of other tasks are listed already so that the check covers them as soon as they
    # appear in compose.yaml. Every service Prometheus scrapes is also on `observability`.
    _SPECS: ClassVar[dict[str, ContainerSpec]] = {
        "kafka": _spec(640, 1.0, published=((9094, 9094),)),
        "kafka-init": _spec(256, 0.5, one_shot=True),
        "postgres": _spec(384, 0.5, published=((5432, 5432),)),
        "rabbitmq": _spec(320, 0.5, networks=(BACKEND, OBSERVABILITY), published=((15672, 15672),)),
        "rabbitmq-init": _spec(64, 0.25, one_shot=True),
        "redis": _spec(64, 0.25, published=((6379, 6379),)),
        "market-data": _spec(128, 0.5, networks=(BACKEND, OBSERVABILITY)),
        "market-data-import": _spec(128, 0.5, one_shot=True),
        "strategy-execution": _spec(384, 1.0, networks=(BACKEND, OBSERVABILITY)),
        "strategy-management": _spec(160, 0.5, networks=(BACKEND, OBSERVABILITY)),
        "strategy-management-worker": _spec(96, 0.25, networks=(BACKEND, OBSERVABILITY)),
        "strategy-outcomes": _spec(160, 0.5, networks=(BACKEND, OBSERVABILITY)),
        "strategy-outcomes-worker": _spec(96, 0.25, networks=(BACKEND, OBSERVABILITY)),
        "gateway": _spec(192, 0.5, networks=(BACKEND, FRONTEND, OBSERVABILITY)),
        "web": _spec(48, 0.25, networks=(FRONTEND,), published=((8080, 8080),)),
        "prometheus": _spec(192, 0.5, networks=(OBSERVABILITY,), published=((9090, 9090),)),
        "loki": _spec(192, 0.5, networks=(OBSERVABILITY,)),
        "alloy": _spec(128, 0.25, networks=(OBSERVABILITY,), published=((12201, 12201),)),
        "grafana": _spec(192, 0.5, networks=(OBSERVABILITY,), published=((3000, 3000),)),
        "kafka-ui": _spec(320, 0.5, published=((8081, 8080),)),
    }
    # Sum of the memory limits of the permanent stack long-running containers (design-i3.md, Resources).
    PERMANENT_STACK_MEMORY_MIB: ClassVar[int] = 3376
    # Services outside the table that are allowed: the acceptance suite runs only on demand.
    _EXEMPT_PROFILES: ClassVar[frozenset[str]] = frozenset({"acceptance"})

    def spec_for(self, service: str) -> ContainerSpec | None:
        """The specification of a service, or None when the table does not list it."""
        return self._SPECS.get(service)

    def is_exempt(self, profiles: list[str]) -> bool:
        """Whether a service belongs only to a profile the table does not cover."""
        return bool(profiles) and set(profiles) <= self._EXEMPT_PROFILES
