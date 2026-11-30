"""Requests from a running check to the host-side orchestrator for one named stack operation.

The container has no Docker access (AGENTS.md rule 9). A check that needs the host to act while it is
observing (for example to restart a service after its page and consumers are in place) leaves a request
file; run.sh performs the operation of that name, records it as a host operation and writes a done file.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from acceptance.polling import Poller

REQUEST_SUFFIX = ".request"
DONE_SUFFIX = ".done"
EXIT_SUFFIX = ".exit"
POLL_INTERVAL_S = 0.5


class HostBridge:
    """File-based handshake with the orchestrator."""

    def __init__(self, directory: Path) -> None:
        """Use directory for the request and done files."""
        self._directory = directory

    def request(self, operation: str, timeout_s: float, arguments: Mapping[str, str] | None = None) -> None:
        """Ask the host to perform the operation (with KEY=VALUE arguments) and wait until it is done."""
        self._directory.mkdir(parents=True, exist_ok=True)
        done = self._directory / f"{operation}{DONE_SUFFIX}"
        done.unlink(missing_ok=True)
        lines = "".join(f"{key}={value}\n" for key, value in (arguments or {}).items())
        pending = self._directory / f"{operation}.pending"
        pending.write_text(lines, encoding="utf-8")
        pending.replace(self._directory / f"{operation}{REQUEST_SUFFIX}")
        Poller(POLL_INTERVAL_S).until_true(done.exists, timeout_s, f"the host to perform '{operation}'")

    def exit_code(self, operation: str) -> int | None:
        """Exit code of the last run of the operation, when the orchestrator recorded it (run-set.sh does)."""
        path = self._directory / f"{operation}{EXIT_SUFFIX}"
        return int(path.read_text(encoding="utf-8").strip()) if path.exists() else None

    def perform(self, operation: str, timeout_s: float, arguments: Mapping[str, str] | None = None) -> None:
        """Request the operation (with KEY=VALUE arguments) and assert that it ran with exit code 0."""
        (self._directory / f"{operation}{EXIT_SUFFIX}").unlink(missing_ok=True)
        self.request(operation, timeout_s, arguments)
        code = self.exit_code(operation)
        assert code == 0, f"the host operation '{operation}' failed with exit code {code}"
