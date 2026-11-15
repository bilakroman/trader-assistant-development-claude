"""Requests from a running check to the host-side orchestrator for one named stack operation.

The container has no Docker access (AGENTS.md rule 9). A check that needs the host to act while it is
observing (for example to restart a service after its page and consumers are in place) leaves a request
file; run.sh performs the operation of that name, records it as a host operation and writes a done file.
"""

from __future__ import annotations

from pathlib import Path

from acceptance.polling import Poller

REQUEST_SUFFIX = ".request"
DONE_SUFFIX = ".done"
POLL_INTERVAL_S = 0.5


class HostBridge:
    """File-based handshake with the orchestrator."""

    def __init__(self, directory: Path) -> None:
        """Use directory for the request and done files."""
        self._directory = directory

    def request(self, operation: str, timeout_s: float) -> None:
        """Ask the host to perform the operation and wait until it is done."""
        self._directory.mkdir(parents=True, exist_ok=True)
        done = self._directory / f"{operation}{DONE_SUFFIX}"
        done.unlink(missing_ok=True)
        (self._directory / f"{operation}{REQUEST_SUFFIX}").touch()
        Poller(POLL_INTERVAL_S).until_true(done.exists, timeout_s, f"the host to perform '{operation}'")
