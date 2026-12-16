"""Command line: input from the environment, one result line, an exit code."""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import TextIO

from agent_log.clock import SystemClock
from agent_log.files import LogFile
from agent_log.model import Entry, RefusedInputError
from agent_log.ports import Clock

LOG_VARIABLE = "AGENT_LOG_LOG"
AUTHOR_VARIABLE = "AGENT_LOG_AUTHOR"
TEXT_VARIABLE = "AGENT_LOG_TEXT"
ROOT_VARIABLE = "AGENT_LOG_ROOT"

EXIT_WRITTEN = 0
EXIT_WRITE_FAILED = 1
EXIT_REFUSED_INPUT = 2


class Application:
    """Append the entry given by the environment."""

    def __init__(self, environment: Mapping[str, str], clock: Clock, out: TextIO, err: TextIO) -> None:
        """Wire the collaborators."""
        self._environment = environment
        self._clock = clock
        self._out = out
        self._err = err

    @classmethod
    def for_host(cls, out: TextIO, err: TextIO) -> "Application":
        """Build with the real environment and clock."""
        return cls(os.environ, SystemClock(), out, err)

    def run(self) -> int:
        """Write one entry and return the exit code."""
        try:
            path = self._log_path()
            entry = Entry.parse(
                self._environment.get(AUTHOR_VARIABLE, ""), self._environment.get(TEXT_VARIABLE, "")
            )
            LogFile(path).append(entry, self._clock)
        except RefusedInputError as error:
            self._err.write(f"agent-log: refused: {error}\n")
            return EXIT_REFUSED_INPUT
        except OSError as error:
            self._err.write(f"agent-log: not written: {error}\n")
            return EXIT_WRITE_FAILED
        self._out.write(f"agent-log: written to {path}\n")
        return EXIT_WRITTEN

    def _log_path(self) -> Path:
        name = self._environment.get(LOG_VARIABLE, "")
        if not name.strip():
            raise RefusedInputError("LOG is empty: name the log file")
        # An absolute name replaces the root.
        return Path(self._environment.get(ROOT_VARIABLE, "")) / name
