"""Reads the rendered Compose configuration (JSON) from standard input and reports violations."""

from __future__ import annotations

import json
import sys

from compose_check.checker import ComposeChecker
from compose_check.table import ContainersTable


class Application:
    """Command line entry."""

    def run(self, document: str) -> int:
        """Exit code: 0 when conforming, 1 with violations printed to standard error."""
        violations = ComposeChecker(ContainersTable()).check(json.loads(document))
        for violation in violations:
            print(f"compose-check: {violation}", file=sys.stderr)
        if violations:
            return 1
        print("compose-check: ok")
        return 0


if __name__ == "__main__":
    sys.exit(Application().run(sys.stdin.read()))
