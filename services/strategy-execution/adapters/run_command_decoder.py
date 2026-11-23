"""Validation and decoding of `run.commands` messages.

Mirrors contracts/schemas/run-command.schema.json by hand: the runtime image does not carry
`/contracts`. Unit tests compare this class with the authoritative schemas.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime

from application.commands import StartRunCommand, StopRunCommand
from domain.timeframe import Timeframe

COMMON_FIELDS = frozenset({"command_id", "type", "schema_version", "issued_at", "producer", "run_id"})
START_FIELDS = COMMON_FIELDS | {"strategy_id", "instrument", "timeframe", "mode"}
START_TYPE = "run.start"
STOP_TYPE = "run.stop"
TIMEFRAMES = frozenset(timeframe.value for timeframe in Timeframe)
MODES = frozenset({"live", "historical"})
PRODUCER = "strategy-management"
SCHEMA_VERSION = 1
INSTRUMENT_PATTERN = re.compile(r"^[A-Z0-9]{3,12}$")
STRATEGY_ID_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
UUID_HYPHEN_POSITIONS = (8, 13, 18, 23)
UUID_LENGTH = 36


class MalformedCommandError(Exception):
    """A message does not satisfy the run command contract."""

    def __init__(self, reason: str, command_id: str | None = None) -> None:
        """Keep the reason and, when it could be read, the command id for the log line."""
        super().__init__(reason)
        self.command_id = command_id


class RunCommandDecoder:
    """Turns the bytes of a command message into a command or rejects them."""

    def decode(self, raw: bytes) -> StartRunCommand | StopRunCommand:
        """Parse and validate; raise `MalformedCommandError` with the reason otherwise."""
        try:
            message = json.loads(raw)
        except ValueError as error:
            raise MalformedCommandError(f"not JSON: {error}") from error
        if not isinstance(message, dict):
            raise MalformedCommandError("message is not an object")
        raw_id = message.get("command_id")
        command_id = raw_id if isinstance(raw_id, str) else None
        try:
            return self._command(message)
        except MalformedCommandError as error:
            raise MalformedCommandError(str(error), command_id) from error

    def _command(self, message: dict[str, object]) -> StartRunCommand | StopRunCommand:
        self._require_fields(message, COMMON_FIELDS)
        command_id = self._uuid(message["command_id"], "command_id")
        run_id = self._uuid(message["run_id"], "run_id")
        self._common_values(message)
        if message["type"] == START_TYPE:
            return self._start(message, command_id, run_id)
        if message["type"] == STOP_TYPE:
            self._exact_fields(message, COMMON_FIELDS)
            return StopRunCommand(command_id, run_id)
        raise MalformedCommandError("type is not a run command type")

    def _start(self, message: dict[str, object], command_id: uuid.UUID, run_id: uuid.UUID) -> StartRunCommand:
        self._require_fields(message, START_FIELDS)
        self._exact_fields(message, START_FIELDS)
        strategy_id = self._text(message["strategy_id"], "strategy_id", STRATEGY_ID_PATTERN)
        instrument = self._text(message["instrument"], "instrument", INSTRUMENT_PATTERN)
        timeframe = message["timeframe"]
        mode = message["mode"]
        if timeframe not in TIMEFRAMES:
            raise MalformedCommandError("timeframe is not a known timeframe")
        if mode not in MODES:
            raise MalformedCommandError("mode is not a known mode")
        return StartRunCommand(command_id, run_id, strategy_id, instrument, str(timeframe), str(mode))

    def _common_values(self, message: dict[str, object]) -> None:
        if message["schema_version"] != SCHEMA_VERSION or isinstance(message["schema_version"], bool):
            raise MalformedCommandError("schema_version is not 1")
        if message["producer"] != PRODUCER:
            raise MalformedCommandError("producer is not strategy-management")
        self._timestamp(message["issued_at"])

    @staticmethod
    def _require_fields(message: dict[str, object], fields: frozenset[str]) -> None:
        missing = sorted(fields - message.keys())
        if missing:
            raise MalformedCommandError(f"missing fields {missing}")

    @staticmethod
    def _exact_fields(message: dict[str, object], allowed: frozenset[str]) -> None:
        unknown = sorted(message.keys() - allowed)
        if unknown:
            raise MalformedCommandError(f"unexpected fields {unknown}")

    @staticmethod
    def _uuid(value: object, name: str) -> uuid.UUID:
        if not isinstance(value, str) or len(value) != UUID_LENGTH:
            raise MalformedCommandError(f"{name} is not a UUID")
        if any(value[position] != "-" for position in UUID_HYPHEN_POSITIONS):
            raise MalformedCommandError(f"{name} is not a UUID")
        try:
            return uuid.UUID(value)
        except ValueError as error:
            raise MalformedCommandError(f"{name} is not a UUID") from error

    @staticmethod
    def _text(value: object, name: str, pattern: re.Pattern[str]) -> str:
        if not isinstance(value, str) or pattern.search(value) is None:
            raise MalformedCommandError(f"{name} has an invalid format")
        return value

    @staticmethod
    def _timestamp(value: object) -> None:
        if not isinstance(value, str) or not value.endswith("Z"):
            raise MalformedCommandError("issued_at is not a UTC timestamp")
        try:
            datetime.fromisoformat(value)
        except ValueError as error:
            raise MalformedCommandError("issued_at is not a timestamp") from error
