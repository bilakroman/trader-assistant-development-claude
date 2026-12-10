"""AC-I7-01 (TD-10): the log of the started market-data container holds the line `service started`.

The set's containers use the local log driver (sets/common/compose.service-set.yaml), which loses no line; the gelf
driver of the dev stack does when nothing listens, which is why the check lives here. The host operation
`market-data-log` (sets/market-data/ops.sh) saves `docker logs` of the container as a fact.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import pytest

from acceptance.bridge import HostBridge
from acceptance.hostfacts import HostFacts
from acceptance.marketset import MarketDataHost

LOG_OPERATION = "market-data-log"
LOG_TIMEOUT_S = 60.0
START_MESSAGE = "service started"
INFO_LEVEL = "info"
REQUEST_FIELDS = ("method", "path", "status")


@dataclass(frozen=True)
class LogLine:
    """One line of the container log: a JSON object, or a line that is not JSON."""

    text: str

    def fields(self) -> dict[str, object]:
        """The JSON object of the line, empty when the line is not JSON."""
        try:
            parsed = json.loads(self.text)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}

    def is_start(self) -> bool:
        """True for the line that says the service started."""
        return self.fields().get("message") == START_MESSAGE

    def is_request(self) -> bool:
        """True for a line of a served request (method, path and status, AGENTS.md "Logging")."""
        fields = self.fields()
        return all(name in fields for name in REQUEST_FIELDS)


class ContainerLog:
    """`docker logs` of the market-data container of the set, read through the host bridge."""

    def __init__(self, bridge: HostBridge, facts: HostFacts) -> None:
        """Use bridge for the operation and facts for the file it leaves."""
        self._bridge = bridge
        self._facts = facts

    def lines(self, name: str) -> list[LogLine]:
        """Save the log as the fact <name> and return its lines in order."""
        self._bridge.perform(LOG_OPERATION, LOG_TIMEOUT_S, {"LOG_NAME": name})
        return [LogLine(text) for text in self._facts.text(f"{name}.log").splitlines() if text.strip()]


@pytest.mark.kind("behaviour")
def test_AC_I7_01_market_data_logs_service_started(
    bridge: HostBridge, host_facts: HostFacts, market_host: MarketDataHost
) -> None:
    """After a restart the new part of the log has one `service started` line, level info, before any request line.

    The log of a container keeps every start, so the lines written by this restart are the ones after the lines
    read before it. The first request is the first line with method, path and status; health and metrics requests
    are not logged above debug, so the readiness wait of the restart adds no such line. The start line must come
    before it (and, as the service logs nothing about a request before it listens, before any served request).
    """
    log = ContainerLog(bridge, host_facts)
    before = log.lines("start-line-before")

    market_host.restart()
    new = log.lines("start-line-after")[len(before) :]

    starts = [line for line in new if line.is_start()]
    assert len(starts) == 1, f"expected one '{START_MESSAGE}' line after the restart, got {len(starts)}: {new}"
    fields = starts[0].fields()
    assert fields.get("level") == INFO_LEVEL, f"the start line is not at level info: {starts[0].text}"
    assert fields.get("service") == "market-data", f"the start line names another service: {starts[0].text}"
    first_start = new.index(starts[0])
    assert not any(line.is_request() for line in new[:first_start]), (
        f"a request was served before the start line: {new[: first_start + 1]}"
    )
