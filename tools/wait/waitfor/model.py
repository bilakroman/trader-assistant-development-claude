"""Outcomes, results, settings and the error of the waiting tool."""

from __future__ import annotations

import enum
import math
from collections.abc import Mapping
from dataclasses import dataclass

PREFIX = "wait-for: "
DIAGNOSIS_INDENT = "  "
DEFAULT_POLL_S = 10.0
DEFAULT_STUCK_MIN_S = 300.0
# A CI run can sit in the queue for many minutes without any visible change.
DEFAULT_CI_STUCK_MIN_S = 900.0
DEFAULT_STUCK_FACTOR = 5.0
DEFAULT_MAX_S = 7200.0
POLL_VARIABLE = "WAIT_POLL_S"
STUCK_MIN_VARIABLE = "WAIT_STUCK_MIN_S"
STUCK_FACTOR_VARIABLE = "WAIT_STUCK_FACTOR"
MAX_VARIABLE = "WAIT_MAX_S"


class WaitError(Exception):
    """The wait cannot go on: bad arguments, a probe error, an unreadable or unknown source."""


class Outcome(enum.Enum):
    """How a wait ended: the label of the result line and the exit code."""

    DONE = ("done", 0)
    FAILED = ("failed", 10)
    ERROR = ("error", 1)
    STUCK = ("stuck", 5)
    TIMEOUT = ("timeout", 3)
    LEFTOVERS = ("leftovers", 6)

    @property
    def label(self) -> str:
        """Return the word of the result line."""
        return self.value[0]

    @property
    def code(self) -> int:
        """Return the exit code."""
        return self.value[1]


@dataclass(frozen=True)
class Event:
    """The waited event happened (done) or happened and failed."""

    outcome: Outcome
    detail: str
    diagnosis: tuple[str, ...] = ()


@dataclass(frozen=True)
class Result:
    """The one outcome of a run of the tool."""

    outcome: Outcome
    subject: str
    detail: str
    waited_s: float | None = None
    diagnosis: tuple[str, ...] = ()

    @property
    def code(self) -> int:
        """Return the exit code."""
        return self.outcome.code

    def lines(self) -> list[str]:
        """Return the result line followed by the diagnosis lines."""
        waited = "" if self.waited_s is None else f" waited={math.floor(self.waited_s)}s"
        outcome = f"RESULT={self.outcome.label} code={self.outcome.code}"
        head = f"{PREFIX}{outcome}{waited} {self.subject}: {self.detail}"
        return [head] + [f"{PREFIX}{DIAGNOSIS_INDENT}{line}" for line in self.diagnosis]


@dataclass(frozen=True)
class Settings:
    """The variables of a wait."""

    poll_s: float
    stuck_min_s: float | None
    stuck_factor: float
    max_s: float

    def stuck_minimum(self, default_s: float) -> float:
        """Return WAIT_STUCK_MIN_S when it is set, else the subcommand's default."""
        return default_s if self.stuck_min_s is None else self.stuck_min_s


class SettingsReader:
    """Reads and validates the WAIT_* variables."""

    def __init__(self, environment: Mapping[str, str]) -> None:
        """Read from `environment`."""
        self._environment = environment

    def read(self) -> Settings:
        """Return the settings; raise WaitError on a value that is not a positive number."""
        minimum = self._environment.get(STUCK_MIN_VARIABLE, "")
        return Settings(
            poll_s=self._number(POLL_VARIABLE, DEFAULT_POLL_S),
            stuck_min_s=self._number(STUCK_MIN_VARIABLE, DEFAULT_STUCK_MIN_S) if minimum else None,
            stuck_factor=self._number(STUCK_FACTOR_VARIABLE, DEFAULT_STUCK_FACTOR),
            max_s=self._number(MAX_VARIABLE, DEFAULT_MAX_S),
        )

    def _number(self, name: str, default: float) -> float:
        text = self._environment.get(name, "")
        if not text:
            return default
        try:
            value = float(text)
        except ValueError as error:
            raise WaitError(f"{name}={text!r} is not a number") from error
        if not math.isfinite(value) or value <= 0:
            raise WaitError(f"{name}={text!r} must be a positive number")
        return value
