"""The automated checks of docs/acceptance.md and the host operations each one depends on."""

from __future__ import annotations

import re
from dataclasses import dataclass

CHECK_NAME_PATTERN = re.compile(r"(AC|NC)_I1_(\d{2})")


@dataclass(frozen=True)
class CheckDefinition:
    """One check: identifier, title and the host operations whose duration belongs to it."""

    check_id: str
    title: str
    host_operations: tuple[str, ...] = ()


class CheckCatalog:
    """All automated checks in the order of docs/acceptance.md (AC-I1-12 is manual)."""

    DEFINITIONS = (
        CheckDefinition("AC-I1-01", "make up from a clean state", ("clean", "up")),
        CheckDefinition("AC-I1-02", "open the page"),
        CheckDefinition("AC-I1-03", "watch the page for 6 x T"),
        CheckDefinition("AC-I1-04", "strategy events, 22 x T"),
        CheckDefinition("AC-I1-05", "reload after two markers"),
        CheckDefinition("AC-I1-06", "make down && make up, same candles", ("ac06-restart",)),
        CheckDefinition("AC-I1-07", "every payload validates", ("contracts",)),
        CheckDefinition("AC-I1-08", "ports, UIDs, secrets, Docker socket", ("inspect", "secrets")),
        CheckDefinition("AC-I1-09", "limits and memory after 5 minutes", ("measure",)),
        CheckDefinition("AC-I1-10", "make lint", ("lint",)),
        CheckDefinition("AC-I1-11", "restart with other generator settings", ("ac11-restart",)),
        CheckDefinition("NC-I1-01", "candles without instrument"),
        CheckDefinition("NC-I1-02", "market-data stopped", ("nc02-stop",)),
        CheckDefinition("NC-I1-03", "malformed candle message", ("nc03-logs",)),
        CheckDefinition("NC-I1-04", "invalid WebSocket frame"),
        CheckDefinition("NC-I1-05", "run process killed", ("nc05-kill", "nc05-observe")),
    )

    @classmethod
    def identifiers(cls) -> tuple[str, ...]:
        """All identifiers in report order."""
        return tuple(definition.check_id for definition in cls.DEFINITIONS)

    @classmethod
    def find(cls, check_id: str) -> CheckDefinition | None:
        """The definition of an identifier, or None."""
        return next((d for d in cls.DEFINITIONS if d.check_id == check_id), None)

    @staticmethod
    def identifier_in(name: str) -> str | None:
        """Extract AC-I1-nn or NC-I1-nn from a test name such as test_AC_I1_04."""
        match = CHECK_NAME_PATTERN.search(name)
        return None if match is None else f"{match.group(1)}-I1-{match.group(2)}"
