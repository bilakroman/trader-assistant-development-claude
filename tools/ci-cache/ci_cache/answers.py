"""Reads the GitHub API answers that ci-cache.sh recorded into a directory."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from ci_cache.model import CacheEntry, CacheInventory, CacheUsage, CiCacheError

USAGE_FILE = "usage.json"
CACHES_FILE = "caches.jsonl"
CLOSED_PULLS_FILE = "closed-pulls.jsonl"


class RecordedAnswers:
    """The answers of `GET .../actions/cache/usage`, `.../actions/caches` and `.../pulls?state=closed`.

    The usage is one JSON object; the caches and the pull requests are JSON lines, one array element per line
    (`gh api --paginate --jq '.actions_caches[]'`).
    """

    def __init__(self, directory: Path) -> None:
        """Take the directory that holds the answer files."""
        self._directory = directory

    def usage(self) -> CacheUsage:
        """Return the repository's cache usage."""
        answer = self._object(self._read(USAGE_FILE), USAGE_FILE)
        return CacheUsage(
            size_bytes=self._integer(answer, "active_caches_size_in_bytes", USAGE_FILE),
            count=self._integer(answer, "active_caches_count", USAGE_FILE),
        )

    def inventory(self) -> CacheInventory:
        """Return every cache entry."""
        return CacheInventory([self._entry(line) for line in self._lines(CACHES_FILE)])

    def closed_pull_requests(self) -> frozenset[int]:
        """Return the numbers of the closed (and merged) pull requests."""
        numbers = set()
        for line in self._lines(CLOSED_PULLS_FILE):
            answer = self._object(line, CLOSED_PULLS_FILE)
            if answer.get("state") == "closed":
                numbers.add(self._integer(answer, "number", CLOSED_PULLS_FILE))
        return frozenset(numbers)

    def _entry(self, line: str) -> CacheEntry:
        answer = self._object(line, CACHES_FILE)
        return CacheEntry(
            entry_id=self._integer(answer, "id", CACHES_FILE),
            key=self._text(answer, "key", CACHES_FILE),
            ref=self._text(answer, "ref", CACHES_FILE),
            size_bytes=self._integer(answer, "size_in_bytes", CACHES_FILE),
            last_accessed_at=self._time(answer, "last_accessed_at", CACHES_FILE),
        )

    def _read(self, name: str) -> str:
        path = self._directory / name
        try:
            return path.read_text(encoding="utf-8")
        except OSError as error:
            raise CiCacheError(f"cannot read {path}: {error.strerror}") from error

    def _lines(self, name: str) -> list[str]:
        return [line for line in self._read(name).splitlines() if line.strip()]

    def _object(self, text: str, source: str) -> dict[str, Any]:
        try:
            answer = json.loads(text)
        except json.JSONDecodeError as error:
            raise CiCacheError(f"{source}: not JSON: {error.msg}") from error
        if not isinstance(answer, dict):
            raise CiCacheError(f"{source}: expected a JSON object")
        return answer

    def _integer(self, answer: dict[str, Any], field: str, source: str) -> int:
        value = answer.get(field)
        if not isinstance(value, int) or isinstance(value, bool):
            raise CiCacheError(f"{source}: field {field!r} is not an integer")
        return value

    def _text(self, answer: dict[str, Any], field: str, source: str) -> str:
        value = answer.get(field)
        if not isinstance(value, str):
            raise CiCacheError(f"{source}: field {field!r} is not a string")
        return value

    def _time(self, answer: dict[str, Any], field: str, source: str) -> datetime:
        text = self._text(answer, field, source)
        try:
            return datetime.fromisoformat(text)
        except ValueError as error:
            raise CiCacheError(f"{source}: field {field!r} is not a time: {text!r}") from error
