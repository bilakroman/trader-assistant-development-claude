"""AC-I7-01 (TD-10) and AC-I8-12 (TD-15): lines of the log of the started market-data container.

AC-I7-01: the log holds the line `service started`. AC-I8-12: a REST request is logged at level info with its
correlation id.

The set's containers use the local log driver (sets/common/compose.service-set.yaml), which loses no line; the
gelf driver of the dev stack does when nothing listens, which is why the check lives here. The host operation
`market-data-log` (sets/market-data/ops.sh) saves `docker logs` of the container as a fact.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass

import httpx
import pytest

from acceptance.bridge import HostBridge
from acceptance.hostfacts import HostFacts
from acceptance.marketset import MarketDataHost

LOG_OPERATION = "market-data-log"
LOG_TIMEOUT_S = 60.0
START_MESSAGE = "service started"
INFO_LEVEL = "info"
REQUEST_FIELDS = ("method", "path_template", "status")
REQUEST_MESSAGE = "request served"
CORRELATION_HEADER = "X-Correlation-Id"
# The base URL of the set's market-data (conftest.MARKET_DATA_URL) and one public route of it.
CANDLES_URL = "http://market-data:8080/api/v1/candles"
CANDLES_ROUTE = "/api/v1/candles"
CANDLES_QUERY = {"instrument": "EURUSD", "timeframe": "M1"}
REQUEST_TIMEOUT_S = 10.0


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
        """True for a line of a served request (method, path template and status, AGENTS.md "Logging")."""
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
    """After a restart the new part of the log has one start line (level info), before any request.

    The log of a container keeps every start, so the lines written by this restart are the ones after the
    lines read before it. The first request is the first line with method, path template and status; health and metrics
    requests are not logged above debug, so the readiness wait of the restart adds no such line. The start
    line must come before it (the service logs no request before it listens).
    """
    log = ContainerLog(bridge, host_facts)
    before = log.lines("start-line-before")

    market_host.restart()
    new = log.lines("start-line-after")[len(before) :]

    starts = [line for line in new if line.is_start()]
    assert len(starts) == 1, (
        f"expected one '{START_MESSAGE}' line after the restart, got {len(starts)}: {new}"
    )
    fields = starts[0].fields()
    assert fields.get("level") == INFO_LEVEL, f"the start line is not at level info: {starts[0].text}"
    assert fields.get("service") == "market-data", f"the start line names another service: {starts[0].text}"
    first_start = new.index(starts[0])
    assert not any(line.is_request() for line in new[:first_start]), (
        f"a request was served before the start line: {new[: first_start + 1]}"
    )


@pytest.mark.kind("behaviour")
def test_AC_I8_12_market_data_logs_a_rest_request_with_its_correlation_id(
    bridge: HostBridge, host_facts: HostFacts
) -> None:
    """One info line per REST request, carrying the correlation id the request was sent with."""
    correlation_id = str(uuid.uuid4())

    response = httpx.get(
        CANDLES_URL,
        params=CANDLES_QUERY,
        headers={CORRELATION_HEADER: correlation_id},
        timeout=REQUEST_TIMEOUT_S,
    )
    log = ContainerLog(bridge, host_facts)
    lines = [
        line for line in log.lines("request-log") if line.fields().get("correlation_id") == correlation_id
    ]

    assert response.status_code == httpx.codes.OK, response.text[:200]
    assert response.headers.get(CORRELATION_HEADER) == correlation_id
    assert len(lines) == 1, f"expected one log line of the request {correlation_id}, got {lines}"
    fields = lines[0].fields()
    assert fields.get("level") == INFO_LEVEL, f"the request line is not at level info: {lines[0].text}"
    assert fields.get("message") == REQUEST_MESSAGE, lines[0].text
    assert lines[0].is_request(), f"method, path template or status is missing: {lines[0].text}"
    assert fields.get("method") == "GET" and fields.get("path_template") == CANDLES_ROUTE, lines[0].text
    assert fields.get("status") == httpx.codes.OK, lines[0].text
