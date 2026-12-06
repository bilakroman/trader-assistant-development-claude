"""Reads the rendered Compose configuration (JSON) from standard input and reports violations."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from compose_check.checker import ComposeChecker
from compose_check.stack_rules import DerivedNamesRule, ImageNameRule, PortVariablesRule
from compose_check.table import ContainersTable

DEFAULT_PORT_OFFSET = 10000
EXIT_VIOLATIONS = 1
EXIT_UNKNOWN_SERVICE = 2


class ServiceScope:
    """Narrows a rendered configuration to one service; the stack-wide volumes and networks are left out."""

    def __init__(self, service: str) -> None:
        self._service = service

    def knows(self, config: dict[str, Any]) -> bool:
        """Whether the configuration has the service."""
        return self._service in config.get("services", {})

    def apply(self, config: dict[str, Any]) -> dict[str, Any]:
        """The configuration with only the service in it."""
        return {
            "name": config.get("name", ""),
            "services": {self._service: config["services"][self._service]},
        }


class Application:
    """Command line entry."""

    def run(
        self,
        document: str,
        shifted_document: str | None = None,
        port_offset: int = DEFAULT_PORT_OFFSET,
        service: str | None = None,
    ) -> int:
        """Exit code: 0 when conforming, 1 with violations, 2 for an unknown service (listed on stderr).

        `shifted_document` is the same render with every host port variable raised by `port_offset`.
        `service` limits the rules to that one service.
        """
        table = ContainersTable()
        config = json.loads(document)
        shifted = json.loads(shifted_document) if shifted_document is not None else None
        if service is not None:
            scope = ServiceScope(service)
            if not scope.knows(config):
                known = ", ".join(sorted(config.get("services", {})))
                print(f"compose-check: unknown service {service}; services: {known}", file=sys.stderr)
                return EXIT_UNKNOWN_SERVICE
            config = scope.apply(config)
            shifted = scope.apply(shifted) if shifted is not None else None
        violations = [
            *ComposeChecker(table).check(config),
            *DerivedNamesRule().check(config),
            *ImageNameRule().check(config),
        ]
        if shifted is not None:
            violations.extend(PortVariablesRule(table, port_offset).check(config, shifted))
        for violation in violations:
            print(f"compose-check: {violation}", file=sys.stderr)
        if violations:
            return EXIT_VIOLATIONS
        print("compose-check: ok")
        return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--shifted", type=Path, help="the configuration rendered with shifted host ports")
    parser.add_argument("--port-offset", type=int, default=DEFAULT_PORT_OFFSET)
    parser.add_argument("--service", help="check the rules of this service only")
    arguments = parser.parse_args()
    shifted_text = arguments.shifted.read_text(encoding="utf-8") if arguments.shifted else None
    sys.exit(Application().run(sys.stdin.read(), shifted_text, arguments.port_offset, arguments.service))
