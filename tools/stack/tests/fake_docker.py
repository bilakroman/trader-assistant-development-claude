#!/usr/bin/env python3
"""A fake `docker` for the script tests: objects and their project labels are in FAKE_DOCKER_STATE (JSON).

Every call is appended to FAKE_DOCKER_LOG. `inspect` answers the label of FAKE_DOCKER_STATE["relabel"][name]
when present, so a test can make an object change its project between the listing and the removal.
"""

import json
import os
import sys
from pathlib import Path
from typing import Any

KINDS = {"ps": "containers", "container": "containers", "network": "networks", "volume": "volumes"}


class FakeDocker:
    """Answers the commands the stack scripts use."""

    def __init__(self, state_file: Path) -> None:
        """Load the state."""
        self._state_file = state_file
        self._state: dict[str, Any] = json.loads(state_file.read_text(encoding="utf-8"))

    def run(self, arguments: list[str]) -> int:
        """Run one command; return its exit code."""
        command, rest = arguments[0], arguments[1:]
        objects: dict[str, str] = self._state[KINDS[command]]
        if command == "ps":
            return self._list(objects, rest)
        action, rest = rest[0], rest[1:]
        if action == "ls":
            return self._list(objects, rest)
        if action == "inspect":
            name = rest[-1]
            print(self._state.get("relabel", {}).get(name, objects.get(name, "")))
            return 0
        if action == "rm":
            for name in (item for item in rest if not item.startswith("-")):
                objects.pop(name, None)
            self._state_file.write_text(json.dumps(self._state), encoding="utf-8")
            return 0
        return 2

    @staticmethod
    def _list(objects: dict[str, str], arguments: list[str]) -> int:
        project = None
        if "--filter" in arguments:
            project = arguments[arguments.index("--filter") + 1].rpartition("=")[2]
        format_text = arguments[arguments.index("--format") + 1] if "--format" in arguments else ""
        for name, label in objects.items():
            if project is not None and label != project:
                continue
            print(label if "Label" in format_text else name)
        return 0


if __name__ == "__main__":
    with open(os.environ["FAKE_DOCKER_LOG"], "a", encoding="utf-8") as log:
        log.write(" ".join(sys.argv[1:]) + "\n")
    if sys.argv[1] == "rm":
        sys.argv[1:2] = ["container", "rm"]
    sys.exit(FakeDocker(Path(os.environ["FAKE_DOCKER_STATE"])).run(sys.argv[1:]))
