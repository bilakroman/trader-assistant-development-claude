"""The status line: reads the session data Claude Code passes on stdin, stores the limits, renders a line."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo
from typing import Any

from usage_limit.model import LimitWindow, UsageLimitError, UsageSnapshot
from usage_limit.ports import Clock, SnapshotStore

SEPARATOR = " · "
UNKNOWN = "n/a"


@dataclass(frozen=True)
class SessionData:
    """The parts of the status line input this tool uses."""

    model_name: str | None
    snapshot: UsageSnapshot | None


class SessionDataParser:
    """Reads the JSON Claude Code passes to the status line command."""

    def parse(self, text: str, now: datetime) -> SessionData:
        """Return the model name and the limits; no limits before the first answer in the session."""
        try:
            document = json.loads(text)
        except ValueError as error:
            raise UsageLimitError(f"status line input is not JSON: {error}") from error
        if not isinstance(document, dict):
            raise UsageLimitError("status line input is not a JSON object")
        return SessionData(self._model_name(document), self._snapshot(document.get("rate_limits"), now))

    @staticmethod
    def _model_name(document: dict[str, Any]) -> str | None:
        model = document.get("model")
        if isinstance(model, dict) and isinstance(model.get("display_name"), str):
            return str(model["display_name"])
        return None

    def _snapshot(self, limits: object, now: datetime) -> UsageSnapshot | None:
        if not isinstance(limits, dict):
            return None
        five_hour = self._window(limits.get("five_hour"))
        seven_day = self._window(limits.get("seven_day"))
        if five_hour is None and seven_day is None:
            return None
        return UsageSnapshot(five_hour, seven_day, now)

    def _window(self, item: object) -> LimitWindow | None:
        if not isinstance(item, dict) or item.get("used_percentage") is None or item.get("resets_at") is None:
            return None
        return LimitWindow(float(item["used_percentage"]), self._time(item["resets_at"]))

    @staticmethod
    def _time(value: object) -> datetime:
        # Claude Code passes the reset time as Unix seconds; an ISO text is accepted as well.
        if isinstance(value, int | float):
            return datetime.fromtimestamp(value, UTC)
        if isinstance(value, str):
            parsed = datetime.fromisoformat(value)
            return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
        raise UsageLimitError(f"reset time has an unknown format: {value!r}")


class StatusLineRenderer:
    """Formats the status line text."""

    def __init__(self, zone: tzinfo | None) -> None:
        """Show times in `zone` (None: the host's local zone)."""
        self._zone = zone

    def render(self, model_name: str | None, snapshot: UsageSnapshot | None, now: datetime) -> str:
        """Return the line: model, five-hour share with its reset time, seven-day share."""
        parts = [model_name] if model_name else []
        five_hour = snapshot.five_hour if snapshot else None
        seven_day = snapshot.seven_day if snapshot else None
        parts.append(f"5h {self._share(five_hour, now)}" + self._reset(five_hour))
        parts.append(f"7d {self._share(seven_day, now)}")
        return SEPARATOR.join(parts)

    @staticmethod
    def _share(window: LimitWindow | None, now: datetime) -> str:
        if window is None:
            return UNKNOWN
        return f"{window.used_at(now):.0f}%"

    def _reset(self, window: LimitWindow | None) -> str:
        if window is None:
            return ""
        return " ↻" + window.resets_at.astimezone(self._zone).strftime("%H:%M")


class StatusLine:
    """One run of the status line command."""

    def __init__(
        self, parser: SessionDataParser, store: SnapshotStore, renderer: StatusLineRenderer, clock: Clock
    ) -> None:
        """Collaborators: the input parser, the shared store, the renderer and the clock."""
        self._parser = parser
        self._store = store
        self._renderer = renderer
        self._clock = clock

    def run(self, text: str) -> str:
        """Store the limits of the session data `text` and return the line to show."""
        now = self._clock.now()
        data = self._parser.parse(text, now)
        snapshot = self._store.merge(data.snapshot) if data.snapshot else self._store.read()
        return self._renderer.render(data.model_name, snapshot, now)
