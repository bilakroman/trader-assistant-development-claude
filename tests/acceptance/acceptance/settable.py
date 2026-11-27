"""The table of service sets of docs/design-i4.md ("Service sets") and the containers a set run started.

The table is written down here independently of the runner configuration (sets/<set>/set.env), so that
AC-I4-03 compares what the runner started with what the design allows, not with itself.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

ACCEPTANCE_SERVICE = "acceptance"
STUB_PREFIX = "stub-"
FIELD_SEPARATOR = "|"
FIELDS_PER_LINE = 4


@dataclass(frozen=True)
class SetRow:
    """One row: the services under test, their infrastructure and the stubs (by the service they replace)."""

    under_test: tuple[str, ...]
    infrastructure: tuple[str, ...]
    stubs: tuple[str, ...]
    on_demand: tuple[str, ...] = ()

    def allowed(self) -> frozenset[str]:
        """Every Compose service that may have a container in the set's project."""
        stub_services = {STUB_PREFIX + name for name in self.stubs}
        return frozenset({*self.under_test, *self.infrastructure, *stub_services, ACCEPTANCE_SERVICE})

    def required(self) -> frozenset[str]:
        """The services that must have a container (one-shot tools run on demand are not required)."""
        return self.allowed() - set(self.on_demand)


class SetTable:
    """docs/design-i4.md, "Service sets" (with kafka-init and rabbitmq-init of the infrastructure)."""

    ROWS = {
        "market-data": SetRow(
            ("market-data", "market-data-import"),
            ("postgres", "kafka", "kafka-init"),
            (),
            ("market-data-import",),
        ),
        "strategy-execution": SetRow(
            ("strategy-execution",), ("kafka", "kafka-init", "rabbitmq", "rabbitmq-init"), ("market-data",)
        ),
        "strategy-management": SetRow(
            ("strategy-management", "strategy-management-worker"),
            ("postgres", "rabbitmq", "rabbitmq-init", "kafka", "kafka-init"),
            (),
        ),
        "strategy-outcomes": SetRow(
            ("strategy-outcomes", "strategy-outcomes-worker"), ("postgres", "kafka", "kafka-init"), ()
        ),
        "gateway": SetRow(
            ("gateway",),
            ("redis", "kafka", "kafka-init"),
            ("market-data", "strategy-management", "strategy-outcomes"),
        ),
        "web": SetRow(("web",), (), ("gateway",)),
    }

    @classmethod
    def row(cls, set_name: str) -> SetRow:
        """The row of a service set; KeyError for the system set or an unknown name."""
        return cls.ROWS[set_name]


@dataclass(frozen=True)
class StartedContainer:
    """A container of the set's project as the host saw it."""

    service: str
    name: str
    state: str
    published_ports: tuple[str, ...]


class ContainerFacts:
    """facts/containers.txt of run-set.sh: `service|name|state|<NetworkSettings.Ports as JSON>` per line."""

    def __init__(self, path: Path) -> None:
        """Parse the file."""
        self._containers = [
            self._parse(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
        ]

    @property
    def containers(self) -> list[StartedContainer]:
        """Every container of the project."""
        return list(self._containers)

    def services(self) -> frozenset[str]:
        """The Compose services that have a container."""
        return frozenset(container.service for container in self._containers)

    @staticmethod
    def _parse(line: str) -> StartedContainer:
        parts = line.split(FIELD_SEPARATOR, FIELDS_PER_LINE - 1)
        if len(parts) != FIELDS_PER_LINE:
            raise ValueError(f"malformed container fact: {line}")
        service, name, state, ports_json = parts
        ports = json.loads(ports_json) or {}
        published = tuple(
            f"{port}->{binding.get('HostIp', '')}:{binding.get('HostPort', '')}"
            for port, bindings in ports.items()
            for binding in bindings or ()
            if binding.get("HostPort")
        )
        return StartedContainer(service, name.lstrip("/"), state, published)
