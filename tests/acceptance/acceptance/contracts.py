"""Validation of every observed payload against /contracts/schemas, with a ledger of the results."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from acceptance.jsontypes import JsonObject

SCHEMA_BASE_ID = "https://trader-assistant.local/contracts/v1/"
MAX_REPORTED_ERRORS = 3


class ContractViolationError(AssertionError):
    """An observed payload does not satisfy its schema."""


class ContractKind(Enum):
    """The payload types of /contracts that the checks observe."""

    CANDLE = "candle.schema.json"
    CANDLE_MESSAGE = "candle-message.schema.json"
    STRATEGY_EVENT = "strategy-event.schema.json"
    STRATEGY_EVENT_MESSAGE = "strategy-event-message.schema.json"
    WS_SERVER_MESSAGE = "ws-message.schema.json#/$defs/server_message"
    WS_CLIENT_MESSAGE = "ws-message.schema.json#/$defs/client_message"
    PROBLEM = "error.schema.json"
    MARKET_SOURCE = "market-source.schema.json"
    CANDLE_LIST = "candle-list"
    RUN = "run.schema.json"
    RUN_MESSAGE = "run-message.schema.json"
    RUN_COMMAND = "run-command.schema.json"
    RUN_STATUS = "run-status.schema.json"
    LATEST_RUN = "latest-run"
    EVENT_PAGE = "event-page"
    SESSION = "session"


@dataclass(frozen=True)
class LedgerSummary:
    """Totals of a validation ledger."""

    valid_by_source: Counter[str] = field(default_factory=Counter)
    invalid: tuple[JsonObject, ...] = ()


class ValidationLedger:
    """Append-only record of validation results, shared by all test processes of a run."""

    def __init__(self, path: Path) -> None:
        """Use path as the ledger file; its directory is created on demand."""
        self._path = path
        self._scope = "unscoped"

    def enter_scope(self, check_id: str) -> None:
        """Attribute the following entries to a check."""
        self._scope = check_id

    def record(self, source: str, kind: ContractKind, valid: bool, detail: str) -> None:
        """Append one result."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"check": self._scope, "source": source, "kind": kind.name, "valid": valid, "detail": detail}
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")

    def summary(self) -> LedgerSummary:
        """Read the totals of the whole run."""
        valid: Counter[str] = Counter()
        invalid: list[JsonObject] = []
        if self._path.exists():
            for line in self._path.read_text(encoding="utf-8").splitlines():
                entry: JsonObject = json.loads(line)
                if entry["valid"]:
                    valid[entry["source"]] += 1
                else:
                    invalid.append(entry)
        return LedgerSummary(valid, tuple(invalid))


class ContractValidator:
    """Validates payloads against the authoritative schemas and records every result."""

    def __init__(self, contracts_dir: Path, ledger: ValidationLedger) -> None:
        """Load all schemas of contracts_dir/schemas; they are mounted read-only, never copied."""
        resources = []
        for path in sorted((contracts_dir / "schemas").glob("*.schema.json")):
            schema = json.loads(path.read_text(encoding="utf-8"))
            resources.append((schema["$id"], Resource.from_contents(schema)))
        self._registry: Registry[Any] = Registry().with_resources(resources)
        self._ledger = ledger
        self._validators: dict[ContractKind, Draft202012Validator] = {}

    def enter_scope(self, check_id: str) -> None:
        """Attribute the following validations to a check."""
        self._ledger.enter_scope(check_id)

    def validate(self, kind: ContractKind, instance: object, source: str) -> None:
        """Validate one payload; record the result; raise ContractViolationError when it is invalid."""
        errors = sorted(
            self._validator(kind).iter_errors(instance),
            key=lambda error: [str(part) for part in error.absolute_path],
        )
        if not errors:
            self._ledger.record(source, kind, True, "")
            return
        detail = "; ".join(
            f"{'/'.join(str(part) for part in error.absolute_path)}: {error.message}"
            for error in errors[:MAX_REPORTED_ERRORS]
        )
        self._ledger.record(source, kind, False, detail)
        raise ContractViolationError(f"{source}: {kind.name} payload violates its schema: {detail}")

    def _validator(self, kind: ContractKind) -> Draft202012Validator:
        if kind not in self._validators:
            self._validators[kind] = Draft202012Validator(
                self._schema_for(kind), registry=self._registry, format_checker=FormatChecker()
            )
        return self._validators[kind]

    @staticmethod
    def _schema_for(kind: ContractKind) -> JsonObject:
        if kind is ContractKind.CANDLE_LIST:
            # Response body of GET /api/v1/candles: gateway.openapi.yaml, schema CandleList.
            return {
                "type": "object",
                "additionalProperties": False,
                "required": ["items"],
                "properties": {
                    "items": {
                        "type": "array",
                        "items": {"$ref": SCHEMA_BASE_ID + ContractKind.CANDLE.value},
                    }
                },
            }
        if kind is ContractKind.LATEST_RUN:
            # GET /api/v1/runs/latest: schema LatestRun of gateway.openapi.yaml.
            return {
                "type": "object",
                "additionalProperties": False,
                "required": ["run"],
                "properties": {
                    "run": {"oneOf": [{"$ref": SCHEMA_BASE_ID + ContractKind.RUN.value}, {"type": "null"}]}
                },
            }
        if kind is ContractKind.EVENT_PAGE:
            # GET /api/v1/runs/{run_id}/events: schema EventPage of gateway.openapi.yaml.
            return {
                "type": "object",
                "additionalProperties": False,
                "required": ["items", "next_after_sequence"],
                "properties": {
                    "items": {
                        "type": "array",
                        "items": {"$ref": SCHEMA_BASE_ID + ContractKind.STRATEGY_EVENT.value},
                    },
                    "next_after_sequence": {"oneOf": [{"type": "integer", "minimum": 0}, {"type": "null"}]},
                },
            }
        if kind is ContractKind.SESSION:
            return {
                "type": "object",
                "additionalProperties": False,
                "required": ["username", "idle_timeout_seconds"],
                "properties": {
                    "username": {"type": "string"},
                    "idle_timeout_seconds": {"type": "integer", "minimum": 1},
                },
            }
        return {"$ref": SCHEMA_BASE_ID + kind.value}
