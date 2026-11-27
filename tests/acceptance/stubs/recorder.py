"""The requests a stub received, with their contract violations; queried by the checks, kept in the run
directory.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from acceptance.jsontypes import JsonObject


@dataclass(frozen=True)
class RecordedRequest:
    """One request (REST call, WebSocket handshake or frame) and what the stub did with it."""

    index: int
    received_at: float
    role: str
    kind: str
    method: str
    path: str
    query: Mapping[str, Sequence[str]]
    operation: str
    status: int
    violations: Sequence[str]
    body: object

    def as_json(self) -> JsonObject:
        """The record as a JSON object."""
        return asdict(self)


class RequestRecorder:
    """Thread-safe record of every request; appended to <directory>/<role>.jsonl when a directory is given."""

    def __init__(self, role: str, directory: Path | None) -> None:
        """Record for role; write a file into directory (None: memory only)."""
        self._role = role
        self._file = None if directory is None else directory / f"{role}.jsonl"
        if self._file is not None:
            self._file.parent.mkdir(parents=True, exist_ok=True)
        self._records: list[RecordedRequest] = []
        self._lock = threading.Lock()

    def record(
        self,
        *,
        kind: str,
        method: str,
        path: str,
        query: Mapping[str, Sequence[str]],
        operation: str,
        status: int,
        violations: Sequence[str],
        body: object,
    ) -> RecordedRequest:
        """Add one record and return it."""
        with self._lock:
            entry = RecordedRequest(
                len(self._records) + 1,
                time.time(),
                self._role,
                kind,
                method,
                path,
                {key: list(values) for key, values in query.items()},
                operation,
                status,
                list(violations),
                body,
            )
            self._records.append(entry)
            if self._file is not None:
                with self._file.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(entry.as_json()) + "\n")
            return entry

    def since(self, index: int) -> list[RecordedRequest]:
        """The records after position index (0: all)."""
        with self._lock:
            return list(self._records[index:])

    def violations_since(self, index: int) -> list[RecordedRequest]:
        """The records after position index that broke the contract."""
        return [entry for entry in self.since(index) if entry.violations]
