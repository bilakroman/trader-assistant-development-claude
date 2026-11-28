"""Adapters to the host: the system clock and the snapshot file shared by all Claude Code sessions."""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from usage_limit.model import LimitWindow, UsageLimitError, UsageSnapshot

WINDOW_NAMES = ("five_hour", "seven_day")


class SystemClock:
    """The real time of the host."""

    def now(self) -> datetime:
        """Return the current UTC time."""
        return datetime.now(UTC)

    def sleep(self, seconds: float) -> None:
        """Wait for `seconds`."""
        time.sleep(seconds)


class SnapshotCodec:
    """Translates a snapshot to the JSON of the file and back."""

    def encode(self, snapshot: UsageSnapshot) -> str:
        """Return the JSON text of `snapshot`."""
        document: dict[str, Any] = {"written_at": snapshot.written_at.isoformat()}
        for name, window in (("five_hour", snapshot.five_hour), ("seven_day", snapshot.seven_day)):
            if window is not None:
                document[name] = {
                    "used_percentage": window.used_percentage,
                    "resets_at": window.resets_at.isoformat(),
                }
        return json.dumps(document, sort_keys=True) + "\n"

    def decode(self, text: str) -> UsageSnapshot:
        """Return the snapshot of the JSON `text`."""
        try:
            document = json.loads(text)
            windows = {name: self._window(document.get(name)) for name in WINDOW_NAMES}
            return UsageSnapshot(
                windows["five_hour"], windows["seven_day"], datetime.fromisoformat(document["written_at"])
            )
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise UsageLimitError(f"the usage file is not valid: {error}") from error

    @staticmethod
    def _window(item: object) -> LimitWindow | None:
        if item is None:
            return None
        if not isinstance(item, dict):
            raise UsageLimitError(f"a window is not a JSON object: {item!r}")
        return LimitWindow(float(item["used_percentage"]), datetime.fromisoformat(item["resets_at"]))


class SnapshotFile:
    """The snapshot in one JSON file, changed under a lock and replaced atomically."""

    def __init__(self, path: Path, codec: SnapshotCodec) -> None:
        """Use the file at `path`; its lock file lies next to it."""
        self._path = path
        self._lock_path = path.with_name(path.name + ".lock")
        self._codec = codec

    def read(self) -> UsageSnapshot | None:
        """Return the stored snapshot, or None when the file does not exist."""
        try:
            text = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        return self._codec.decode(text)

    def merge(self, snapshot: UsageSnapshot) -> UsageSnapshot:
        """Combine `snapshot` with the stored one under the lock, store and return the result."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock_path.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            merged = snapshot.merged_with(self._readable_or_none())
            self._replace(self._codec.encode(merged))
        return merged

    def _readable_or_none(self) -> UsageSnapshot | None:
        # A damaged file must not stop the status line for good: the new snapshot replaces it.
        try:
            return self.read()
        except UsageLimitError:
            return None

    def _replace(self, text: str) -> None:
        handle, temporary = tempfile.mkstemp(dir=self._path.parent, prefix=self._path.name + ".")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(text)
            os.replace(temporary, self._path)
        except OSError:
            Path(temporary).unlink(missing_ok=True)
            raise
