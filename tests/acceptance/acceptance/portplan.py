"""The host ports the stack under test publishes (docs/design.md table plus the port variables of design-i3.md)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class PortPlan:
    """service -> published host port, as set by the orchestrator (working port plus the test offset)."""

    by_service: dict[str, str]

    @classmethod
    def from_environment(cls) -> PortPlan:
        """Parse PUBLISHED_PORTS=service=port,service=port."""
        entries = [item.split("=", 1) for item in os.environ["PUBLISHED_PORTS"].split(",") if "=" in item]
        return cls({name: port for name, port in entries})

    def ports_of(self, service: str) -> set[str]:
        """The ports a service may publish."""
        return {self.by_service[service]} if service in self.by_service else set()

    def web_port(self) -> str:
        """The port of the web interface."""
        return self.by_service["web"]
