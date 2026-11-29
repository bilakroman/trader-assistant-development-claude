"""Adapter: the lead sessions and subagents of the project, from the Claude Code transcript directory."""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from agent_status.model import AgentKind, AgentSnapshot
from agent_status.ports import Clock
from agent_status.transcripts import ParsedTranscript, TranscriptParser

SUBAGENT_PREFIX = "agent-"
SHORT_ID = 8


class TranscriptStore:
    """Reads the transcripts changed within the window: `<session>.jsonl`, `<session>/subagents/*.jsonl`."""

    def __init__(self, directory: Path, parser: TranscriptParser, clock: Clock, window: timedelta) -> None:
        """Take the transcript directory of the project, the parser, the clock and the window."""
        self._directory = directory
        self._parser = parser
        self._clock = clock
        self._window = window

    def agents(self) -> list[AgentSnapshot]:
        """Return each recent lead session followed by its recent subagents, oldest session first."""
        since = self._clock.now() - self._window
        snapshots: list[AgentSnapshot] = []
        for transcript in sorted(self._recent(self._directory.glob("*.jsonl"), since), key=self._modified):
            snapshots.extend(self._session(transcript, since))
        return snapshots

    def _session(self, transcript: Path, since: datetime) -> list[AgentSnapshot]:
        lead = self._read(transcript)
        if lead.last_event_at is None:
            return []
        session_dir = transcript.with_suffix("")
        label = self._title(session_dir) or f"lead {transcript.stem[:SHORT_ID]}"
        result = [self._snapshot(transcript.stem, label, AgentKind.LEAD, lead, None)]
        subagents = self._recent((session_dir / "subagents").glob(f"{SUBAGENT_PREFIX}*.jsonl"), since)
        for path in sorted(subagents, key=self._modified):
            result.extend(self._subagent(path, lead))
        return result

    def _subagent(self, path: Path, lead: ParsedTranscript) -> list[AgentSnapshot]:
        parsed = self._read(path)
        if parsed.last_event_at is None:
            return []
        agent_id = path.stem.removeprefix(SUBAGENT_PREFIX)
        failure = lead.subagent_failures.get(agent_id)
        failed = failure is not None and failure[0] >= parsed.last_event_at
        description = self._meta(path).get("description")
        label = f"  └ {description or agent_id[:SHORT_ID]}"
        return [
            self._snapshot(
                agent_id, label, AgentKind.SUBAGENT, parsed, failure[1] if failed and failure else None
            )
        ]

    @staticmethod
    def _snapshot(
        agent_id: str, label: str, kind: AgentKind, parsed: ParsedTranscript, failure: str | None
    ) -> AgentSnapshot:
        if parsed.last_event_at is None:
            raise ValueError("a transcript without events has no snapshot")
        return AgentSnapshot(
            agent_id,
            label,
            kind,
            parsed.last_event_at,
            parsed.last_action,
            parsed.turn_state,
            parsed.tasks,
            failure,
        )

    def _read(self, path: Path) -> ParsedTranscript:
        with path.open(encoding="utf-8", errors="replace") as lines:
            return self._parser.parse(lines)

    def _recent(self, paths: Iterable[Path], since: datetime) -> list[Path]:
        return [path for path in paths if self._modified(path) >= since]

    @staticmethod
    def _modified(path: Path) -> datetime:
        return datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)

    @staticmethod
    def _title(session_dir: Path) -> str:
        data = TranscriptStore._json(session_dir / "custom-title.json")
        return str(data.get("customTitle") or "")

    @staticmethod
    def _meta(path: Path) -> dict[str, object]:
        return TranscriptStore._json(path.with_name(path.stem + ".meta.json"))

    @staticmethod
    def _json(path: Path) -> dict[str, object]:
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}
