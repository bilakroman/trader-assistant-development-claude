"""Port: counters of the command handling."""

from __future__ import annotations

from abc import ABC, abstractmethod

from application.commands import CommandResult, CommandType


class CommandMetrics(ABC):
    """Counts handled commands."""

    @abstractmethod
    def command_handled(self, command_type: CommandType, result: CommandResult) -> None:
        """Count one command with its outcome."""
