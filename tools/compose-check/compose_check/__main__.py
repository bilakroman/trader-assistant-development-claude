"""Reads the rendered Compose configuration (JSON) from standard input and reports violations."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from compose_check.checker import ComposeChecker
from compose_check.stack_rules import DerivedNamesRule, ImageNameRule, MemorySumRule, PortVariablesRule
from compose_check.table import ContainersTable

DEFAULT_PORT_OFFSET = 10000


class Application:
    """Command line entry."""

    def run(
        self, document: str, shifted_document: str | None = None, port_offset: int = DEFAULT_PORT_OFFSET
    ) -> int:
        """Exit code: 0 when conforming, 1 with violations printed to standard error.

        `shifted_document` is the same render with every host port variable raised by `port_offset`.
        """
        table = ContainersTable()
        config = json.loads(document)
        violations = [
            *ComposeChecker(table).check(config),
            *DerivedNamesRule().check(config),
            *MemorySumRule(table).check(config),
            *ImageNameRule().check(config),
        ]
        if shifted_document is not None:
            violations.extend(
                PortVariablesRule(table, port_offset).check(config, json.loads(shifted_document))
            )
        for violation in violations:
            print(f"compose-check: {violation}", file=sys.stderr)
        if violations:
            return 1
        print("compose-check: ok")
        return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--shifted", type=Path, help="the configuration rendered with shifted host ports")
    parser.add_argument("--port-offset", type=int, default=DEFAULT_PORT_OFFSET)
    arguments = parser.parse_args()
    shifted_text = arguments.shifted.read_text(encoding="utf-8") if arguments.shifted else None
    sys.exit(Application().run(sys.stdin.read(), shifted_text, arguments.port_offset))
