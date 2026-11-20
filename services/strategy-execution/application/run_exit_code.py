"""Exit codes of a run process that tell the supervisor why the run ended itself."""

from __future__ import annotations

from enum import Enum

from domain.run_status import StatusReason


class RunExitCode(Enum):
    """A run process exits with one of these codes when it fails for a reason the contract names."""

    START_REJECTED = (
        3,
        StatusReason.START_REJECTED,
        "market-data does not serve a timeframe the strategy declares",
    )
    DATA_REWOUND = (
        4,
        StatusReason.DATA_REWOUND,
        "the data source started again: a candle is earlier than the previous one",
    )

    def __init__(self, code: int, reason: StatusReason, detail: str) -> None:
        """Bind the process exit code to the reason and detail reported for it."""
        self.code = code
        self.reason = reason
        self.detail = detail

    @classmethod
    def from_code(cls, code: int | None) -> RunExitCode | None:
        """Return the exit code with this number, or None for any other exit."""
        return next((exit_code for exit_code in cls if exit_code.code == code), None)
