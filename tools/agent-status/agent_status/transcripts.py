"""Reading of Claude Code transcripts (JSON lines): last action, turn state, background tasks, end notices."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from agent_status.model import BackgroundTask, TaskEnd, TaskKind, TaskOutcome, TurnState

ACTION_WIDTH = 90
NOTIFICATION = re.compile(r"<task-notification>(.*?)</task-notification>", re.DOTALL)
OUTPUT_FILE = re.compile(r"Output is being written to: (\S+?\.output)")
INTERRUPTED = "[Request interrupted"
OUTCOMES = {"completed": TaskOutcome.COMPLETED, "failed": TaskOutcome.FAILED}


@dataclass(frozen=True)
class ParsedTranscript:
    """The facts of one transcript that the status needs."""

    last_event_at: datetime | None
    last_action: str
    turn_state: TurnState
    tasks: tuple[BackgroundTask, ...]
    subagent_failures: dict[str, tuple[datetime, str]]


@dataclass
class _Reading:
    """Mutable state while one transcript is read; never leaves the parser."""

    last_event_at: datetime | None = None
    last_action: str = ""
    turn_state: TurnState = TurnState.TURN_ENDED
    pending_tools: dict[str, dict[str, Any]] = field(default_factory=dict)
    tasks: dict[str, BackgroundTask] = field(default_factory=dict)
    subagent_failures: dict[str, tuple[datetime, str]] = field(default_factory=dict)


class TranscriptParser:
    """Turns the lines of one transcript into ParsedTranscript."""

    def parse(self, lines: Iterable[str]) -> ParsedTranscript:
        """Read every line; lines that are not JSON objects (a line being written) are skipped."""
        reading = _Reading()
        for line in lines:
            entry = self._decode(line)
            if entry is not None:
                self._apply(reading, entry)
        return ParsedTranscript(
            reading.last_event_at,
            reading.last_action,
            reading.turn_state,
            tuple(reading.tasks.values()),
            reading.subagent_failures,
        )

    @staticmethod
    def _decode(line: str) -> dict[str, Any] | None:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            return None
        return entry if isinstance(entry, dict) else None

    def _apply(self, reading: _Reading, entry: dict[str, Any]) -> None:
        kind = entry.get("type")
        if kind == "attachment":
            self._apply_attachment(reading, entry)
            return
        if kind not in ("user", "assistant"):
            return
        at = datetime.fromisoformat(str(entry["timestamp"]))
        reading.last_event_at = at
        message = entry.get("message") or {}
        if kind == "assistant":
            self._apply_assistant(reading, message.get("content"))
        else:
            self._apply_user(reading, at, entry, message.get("content"))

    def _apply_attachment(self, reading: _Reading, entry: dict[str, Any]) -> None:
        """Notices queued while the agent works arrive as attachments; they do not change the turn."""
        attachment = entry.get("attachment") or {}
        prompt = attachment.get("prompt") if isinstance(attachment, dict) else None
        stamp = entry.get("timestamp")
        at = datetime.fromisoformat(str(stamp)) if stamp else reading.last_event_at
        if isinstance(prompt, str) and at is not None:
            self._apply_notifications(reading, at, prompt)

    def _apply_assistant(self, reading: _Reading, content: object) -> None:
        for block in self._blocks(content):
            if block.get("type") == "tool_use":
                tool_input = block.get("input") or {}
                reading.pending_tools[str(block["id"])] = {"name": block.get("name", ""), "input": tool_input}
                reading.last_action = self._describe(str(block.get("name", "")), tool_input)
            elif block.get("type") == "text" and str(block.get("text", "")).strip():
                reading.last_action = self._shorten("reply: " + str(block["text"]).strip())
        reading.turn_state = TurnState.TOOL_RUNNING if reading.pending_tools else TurnState.TURN_ENDED

    def _apply_user(self, reading: _Reading, at: datetime, entry: dict[str, Any], content: object) -> None:
        texts: list[str] = [content] if isinstance(content, str) else []
        for block in self._blocks(content):
            if block.get("type") == "tool_result":
                self._apply_tool_result(reading, at, block, entry.get("toolUseResult"))
            elif block.get("type") == "text":
                texts.append(str(block.get("text", "")))
        for text in texts:
            self._apply_notifications(reading, at, text)
        interrupted = any(text.startswith(INTERRUPTED) for text in texts)
        if interrupted:
            reading.pending_tools.clear()
        ends_turn = interrupted or bool(entry.get("toolEndsTurn"))
        reading.turn_state = TurnState.TURN_ENDED if ends_turn else TurnState.MODEL_TURN

    def _apply_tool_result(
        self, reading: _Reading, at: datetime, block: dict[str, Any], result: object
    ) -> None:
        use = reading.pending_tools.pop(str(block.get("tool_use_id")), None)
        if use is None or not isinstance(result, dict):
            return
        name = str(use["name"])
        tool_input: dict[str, Any] = use["input"]
        if result.get("backgroundTaskId"):
            task_id = str(result["backgroundTaskId"])
            output = OUTPUT_FILE.search(self._text_of(block.get("content")))
            path = Path(output.group(1)) if output else None
            description = self._describe(name, tool_input)
            reading.tasks[task_id] = BackgroundTask(
                task_id, TaskKind.COMMAND, description, path, at, None, None
            )
        elif name == "Monitor" and result.get("taskId"):
            task_id = str(result["taskId"])
            description = self._describe(name, tool_input)
            timeout = result.get("timeoutMs")
            expires = (
                at + timedelta(milliseconds=float(timeout)) if isinstance(timeout, int | float) else None
            )
            reading.tasks[task_id] = BackgroundTask(
                task_id, TaskKind.MONITOR, description, None, at, None, expires
            )
        elif name == "TaskStop" and str(result.get("message", "")).startswith("Successfully"):
            self._end(
                reading, str(tool_input.get("task_id", "")), TaskEnd(at, TaskOutcome.STOPPED, "stopped")
            )

    def _apply_notifications(self, reading: _Reading, at: datetime, text: str) -> None:
        for match in NOTIFICATION.finditer(text):
            body = match.group(1)
            task_id = self._tag(body, "task-id")
            status = self._tag(body, "status")
            if not task_id or not status:
                continue
            summary = self._tag(body, "summary")
            outcome = OUTCOMES.get(status, TaskOutcome.STOPPED)
            if task_id in reading.tasks:
                self._end(reading, task_id, TaskEnd(at, outcome, summary))
            elif outcome is TaskOutcome.FAILED and summary.startswith("Agent "):
                reading.subagent_failures[task_id] = (at, summary)

    @staticmethod
    def _end(reading: _Reading, task_id: str, end: TaskEnd) -> None:
        task = reading.tasks.get(task_id)
        if task is not None and task.is_running:
            reading.tasks[task_id] = task.ended(end)

    @staticmethod
    def _tag(body: str, name: str) -> str:
        found = re.search(rf"<{name}>(.*?)</{name}>", body, re.DOTALL)
        return found.group(1).strip() if found else ""

    @staticmethod
    def _blocks(content: object) -> list[dict[str, Any]]:
        if not isinstance(content, list):
            return []
        return [block for block in content if isinstance(block, dict)]

    @staticmethod
    def _text_of(content: object) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return " ".join(str(block.get("text", "")) for block in content if isinstance(block, dict))
        return ""

    def _describe(self, name: str, tool_input: dict[str, Any]) -> str:
        detail = (
            tool_input.get("description")
            or tool_input.get("command")
            or tool_input.get("file_path")
            or tool_input.get("pattern")
            or ""
        )
        first_line = str(detail).strip().splitlines()[0] if str(detail).strip() else ""
        return self._shorten(f"{name}: {first_line}" if first_line else name)

    @staticmethod
    def _shorten(text: str) -> str:
        flat = " ".join(text.split())
        return flat if len(flat) <= ACTION_WIDTH else flat[: ACTION_WIDTH - 1] + "…"
