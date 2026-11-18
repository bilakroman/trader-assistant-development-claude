"""The automated checks of docs/acceptance.md (iteration 2 and the iteration 1 checks it keeps)."""

from __future__ import annotations

import re
from dataclasses import dataclass

CHECK_NAME_PATTERN = re.compile(r"(AC|NC)_I([12])_(\d{2})")
DERIVED_CHECK = "AC-I2-17"
DERIVED_FROM = ("AC-I1-02", "AC-I1-03", "AC-I1-06", "AC-I1-07", "AC-I1-11")


@dataclass(frozen=True)
class CheckDefinition:
    """One check: identifier, title and the host operations whose duration belongs to it."""

    check_id: str
    title: str
    host_operations: tuple[str, ...] = ()


class CheckCatalog:
    """All automated checks in the order of docs/acceptance.md (AC-I2-16 and AC-I2-18 are not run here)."""

    DEFINITIONS = (
        CheckDefinition(
            "AC-I2-01", "clean start, 16 healthy containers, start order", ("clean", "secrets-generate", "up")
        ),
        CheckDefinition("AC-I2-02", "no session: only the login form, 401 everywhere"),
        CheckDefinition("AC-I2-03", "login, cookie flags, wrong password, audit line"),
        CheckDefinition("AC-I2-04", "idle timeout 60 s, expiry and logout", ("idle60-set", "idle60-restore")),
        CheckDefinition("AC-I2-05", "timeframes M1, M5, M15 and aggregation"),
        CheckDefinition("AC-I2-06", "start the run: M5 events and markers, second start 409"),
        CheckDefinition("AC-I2-07", "stop the run, start another"),
        CheckDefinition("AC-I2-08", "reload with an active and a stopped run"),
        CheckDefinition("AC-I2-09", "make down && make up with an active run", ("ac09-restart",)),
        CheckDefinition(
            "AC-I2-10",
            "gateway restart and buffer overflow",
            ("ac10-restart-gateway", "ac10-small-buffer", "ac10-default-buffer"),
        ),
        CheckDefinition(
            "AC-I2-11", "market-data stopped for 4 x T", ("ac11-stop-market-data", "ac11-start-market-data")
        ),
        CheckDefinition("AC-I2-12", "Grafana, Prometheus, Loki, correlation id"),
        CheckDefinition("AC-I2-13", "every observed payload validates", ("contracts",)),
        CheckDefinition(
            "AC-I2-14",
            "ports, UIDs, secrets, isolation, audit",
            ("inspect", "secrets", "secrets-history", "audit"),
        ),
        CheckDefinition("AC-I2-15", "limits and memory after 10 minutes", ("measure",)),
        CheckDefinition("AC-I2-17", "iteration 1 checks AC-I1-02, 03, 06, 07, 11"),
        CheckDefinition("AC-I2-19", "administrator access", ("admin-tools-up", "admin-info")),
        CheckDefinition("AC-I2-20", "markers across timeframes"),
        CheckDefinition(
            "AC-I2-21",
            "interface additions",
            ("ac21-stop-outcomes", "ac21-start-outcomes", "ac21-stop-market-data", "ac21-start-market-data"),
        ),
        CheckDefinition("NC-I2-01", "candles of an unserved instrument"),
        CheckDefinition("NC-I2-02", "invalid run start requests"),
        CheckDefinition("NC-I2-03", "stop of an unknown run"),
        CheckDefinition("NC-I2-04", "run process killed", ("nc04-kill",)),
        CheckDefinition("NC-I2-05", "outcomes worker stopped", ("nc05-stop-worker", "nc05-start-worker")),
        CheckDefinition("NC-I2-06", "malformed command"),
        CheckDefinition(
            "NC-I2-07", "rabbitmq stopped during start", ("nc07-stop-rabbitmq", "nc07-start-rabbitmq")
        ),
        CheckDefinition("NC-I2-08", "invalid WebSocket frame"),
        CheckDefinition("AC-I1-02", "(I1) open the page"),
        CheckDefinition("AC-I1-03", "(I1) watch the page for 6 x T"),
        CheckDefinition("AC-I1-06", "(I1) make down && make up, same candles"),
        CheckDefinition("AC-I1-07", "(I1) every payload validates"),
        CheckDefinition("AC-I1-11", "(I1) restart with other generator settings", ("ac1-11-restart",)),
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
        """Extract AC-I2-nn, NC-I2-nn or AC-I1-nn from a test name such as test_AC_I2_04."""
        match = CHECK_NAME_PATTERN.search(name)
        return None if match is None else f"{match.group(1)}-I{match.group(2)}-{match.group(3)}"
