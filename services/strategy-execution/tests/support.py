"""Helpers shared by unit and integration tests: contract schemas and sample objects."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from domain.candle import Candle

CONTRACTS_DIR = Path(os.environ.get("CONTRACTS_DIR", "/contracts"))
FIRST_OPEN_TIME = datetime(2026, 1, 5, 5, 0, tzinfo=UTC)


class ContractSchemas:
    """Validators built from the authoritative JSON Schemas in /contracts/schemas."""

    def __init__(self) -> None:
        """Load every schema file into one registry."""
        schemas = {
            path.name: json.loads(path.read_text(encoding="utf-8"))
            for path in (CONTRACTS_DIR / "schemas").glob("*.schema.json")
        }
        self._schemas = schemas
        self._registry: Registry = Registry().with_resources(
            [(schema["$id"], Resource.from_contents(schema)) for schema in schemas.values()]
        )

    def errors(self, schema_name: str, instance: object) -> list[str]:
        """Return the validation errors of `instance` against the named schema (empty = valid)."""
        validator = Draft202012Validator(
            self._schemas[schema_name], registry=self._registry, format_checker=FormatChecker()
        )
        return [error.message for error in validator.iter_errors(instance)]

    def is_valid(self, schema_name: str, instance: object) -> bool:
        """Tell whether `instance` satisfies the named schema."""
        return not self.errors(schema_name, instance)


def candle(
    index: int = 0, *, closed: bool = True, sequence: int | None = None, instrument: str = "EURUSD"
) -> Candle:
    """Build the index-th contiguous M1 candle."""
    return Candle(
        instrument=instrument,
        timeframe="M1",
        open_time=FIRST_OPEN_TIME + timedelta(minutes=index),
        open=Decimal("1.08000"),
        high=Decimal("1.08100"),
        low=Decimal("1.07900"),
        close=Decimal("1.08050") + Decimal(index) / Decimal(100000),
        is_closed=closed,
        sequence=index + 1 if sequence is None else sequence,
    )


def bar(
    timeframe: str,
    open_time: datetime,
    *,
    open_: str = "1.08000",
    high: str = "1.08100",
    low: str = "1.07900",
    close: str = "1.08050",
    sequence: int = 1,
    closed: bool = True,
) -> Candle:
    """Build a candle of any timeframe at any time, with prices given as decimal strings."""
    return Candle(
        instrument="EURUSD",
        timeframe=timeframe,
        open_time=open_time,
        open=Decimal(open_),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
        is_closed=closed,
        sequence=sequence,
    )
