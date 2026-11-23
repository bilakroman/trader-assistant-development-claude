"""Facts that the host-side orchestrator (run.sh) collected; the containers only read them."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from acceptance.jsontypes import JsonDocument, JsonObject

OPERATIONS_FILE = "ops.jsonl"


class MissingFactError(AssertionError):
    """A fact the check needs was not collected, so the check cannot pass."""


@dataclass(frozen=True)
class HostOperation:
    """One operation performed on the stack by the orchestrator."""

    name: str
    exit_code: int
    started_epoch_ms: int
    seconds: float


class HostFacts:
    """Read access to the facts directory."""

    def __init__(self, facts_dir: Path) -> None:
        """Use facts_dir as the source of facts."""
        self._dir = facts_dir

    def operation(self, name: str) -> HostOperation:
        """Return the latest recorded operation with this name."""
        for entry in reversed(self.json_lines(OPERATIONS_FILE)):
            if entry["name"] == name:
                return HostOperation(
                    name, int(entry["exit_code"]), int(entry["started_epoch_ms"]), float(entry["seconds"])
                )
        raise MissingFactError(f"operation '{name}' was not performed by the orchestrator")

    def operation_seconds(self, names: Iterable[str]) -> float:
        """Total duration of the named operations that were performed."""
        known = {entry["name"]: float(entry["seconds"]) for entry in self._operations()}
        return sum(known.get(name, 0.0) for name in names)

    def exists(self, name: str) -> bool:
        """Whether a fact file exists."""
        return (self._dir / name).exists()

    def text(self, name: str) -> str:
        """Content of a fact file."""
        path = self._dir / name
        if not path.exists():
            raise MissingFactError(f"fact '{name}' was not collected")
        return path.read_text(encoding="utf-8")

    def json(self, name: str) -> JsonDocument:
        """Content of a JSON fact file."""
        return json.loads(self.text(name))

    def json_lines(self, name: str) -> list[JsonObject]:
        """Content of a JSON-lines fact file; a JSON array on a single line is flattened."""
        entries: list[JsonObject] = []
        for line in self.text(name).splitlines():
            if not line.strip():
                continue
            decoded = json.loads(line)
            entries.extend(decoded if isinstance(decoded, list) else [decoded])
        return entries

    def _operations(self) -> list[JsonObject]:
        return self.json_lines(OPERATIONS_FILE) if self.exists(OPERATIONS_FILE) else []
