"""Checks of the gateway set: pause and resume of the replay through the gateway (AC-I9-13, NC-I9-03).

The market-data stub answers the two requests by the contract (the source state; 409 in generator mode and
after `finished`); what the gateway answers is compared with what the stub answers to the same request
(ws-protocol.md, "Replay pause"; gateway.openapi.yaml). The list of protected operations of AC-I2-02 is read
from gateway.openapi.yaml and so holds both requests too; NC-I9-03 adds that the replay goes on.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from acceptance.bridge import HostBridge
from acceptance.gatewayset import ProblemRelay
from acceptance.polling_http import HealthProbe
from acceptance.rest import GatewayApi
from acceptance.stubclient import StubClient

GATEWAY_LIVE_URL = "http://gateway:8080/health/live"
INSTRUMENT = "EURUSD"
SOURCE_PATH = "/api/v1/source"
PAUSE_PATH = "/api/v1/source/pause"
RESUME_PATH = "/api/v1/source/resume"
REPLAY_CURSOR = "2025-03-10T04:05:00Z"
BRIDGE_TIMEOUT_S = 180.0
HTTP_OK = 200
HTTP_UNAUTHORIZED = 401
HTTP_CONFLICT = 409
HTTP_BAD_GATEWAY = 502
# (path, operationId of market-data, state of the source afterwards); each request twice: it is idempotent.
SWITCHES = (
    (PAUSE_PATH, "pauseSource", "paused"),
    (PAUSE_PATH, "pauseSource", "paused"),
    (RESUME_PATH, "resumeSource", "running"),
    (RESUME_PATH, "resumeSource", "running"),
)
BOTH_PATHS = (PAUSE_PATH, RESUME_PATH)


class Replay:
    """The replay of the market-data stub."""

    def __init__(self, stub: StubClient) -> None:
        """Control stub."""
        self._stub = stub

    @property
    def stub(self) -> StubClient:
        """The market-data stub."""
        return self._stub

    def running(self) -> None:
        """A replay at a cursor."""
        self._stub.control("mode", INSTRUMENT, {"mode": "replay"})
        self._stub.control("replay", INSTRUMENT, {"state": "running", "cursor_time": REPLAY_CURSOR})

    def finished(self) -> None:
        """A replay after its last candle (the stub's state at start)."""
        self._stub.control("mode", INSTRUMENT, {"mode": "replay"})
        self._stub.control("replay", INSTRUMENT, {"state": "finished"})

    def generator(self) -> None:
        """Generator mode."""
        self._stub.control("mode", INSTRUMENT, {"mode": "generator"})


@pytest.fixture
def replay(stubs: dict[str, StubClient]) -> Iterator[Replay]:
    """The stub's replay, running at a cursor; finished again afterwards."""
    controlled = Replay(stubs["market-data"])
    controlled.running()
    yield controlled
    controlled.finished()


@pytest.mark.kind("behaviour")
def test_AC_I9_13_pause_and_resume_are_passed_on_with_their_answers(
    api: GatewayApi, market_data_direct: GatewayApi, replay: Replay
) -> None:
    """With a session: 200 with market-data's source state, one request forwarded; its 409 passed on."""
    for path, operation, state in SWITCHES:
        mark = replay.stub.request_count()
        reply = api.call("POST", path)
        assert reply.status_code == HTTP_OK, f"{path}: {reply.status_code} {reply.body}"
        forwarded = [r for r in replay.stub.requests(mark) if r["operation"] == operation]
        assert len(forwarded) == 1, f"{path}: the gateway forwarded {len(forwarded)} requests"
        assert reply.body["state"] == state, f"{path}: {reply.body}"
        direct = market_data_direct.call("GET", SOURCE_PATH)
        assert reply.body == direct.body, f"{path}: gateway {reply.body}, market-data {direct.body}"
    for situation, prepare in (("finished", replay.finished), ("generator mode", replay.generator)):
        prepare()
        for path in BOTH_PATHS:
            mark = replay.stub.request_count()
            reply = api.call("POST", path)
            assert (reply.status_code, reply.body.get("code")) == (HTTP_CONFLICT, "CONFLICT"), (
                f"{situation} {path}: {reply.status_code} {reply.body}"
            )
            assert len(replay.stub.requests(mark)) == 1, f"{situation} {path}: not forwarded once"
            ProblemRelay.assert_relayed(reply, market_data_direct.call("POST", path), f"{situation}: {path}")


@pytest.mark.kind("behaviour")
def test_AC_I9_13_an_unreachable_market_data_answers_502(
    api: GatewayApi, bridge: HostBridge, replay: Replay
) -> None:
    """With market-data stopped both requests are 502 UPSTREAM_UNAVAILABLE and the gateway stays alive."""
    bridge.perform("stop-market-data", BRIDGE_TIMEOUT_S)
    try:
        for path in BOTH_PATHS:
            reply = api.call("POST", path)
            assert reply.status_code == HTTP_BAD_GATEWAY, f"{path}: {reply.status_code} {reply.body}"
            assert reply.body["code"] == "UPSTREAM_UNAVAILABLE", f"{path}: {reply.body}"
        assert HealthProbe(GATEWAY_LIVE_URL).is_ok(), "the gateway is not alive"
    finally:
        bridge.perform("start-market-data", BRIDGE_TIMEOUT_S)


@pytest.mark.kind("behaviour")
def test_NC_I9_03_without_a_session_both_requests_are_refused_and_the_replay_goes_on(
    anonymous: GatewayApi, market_data_direct: GatewayApi, replay: Replay
) -> None:
    """401 UNAUTHORIZED, nothing reaches market-data, the state of the source is what it was."""
    mark = replay.stub.request_count()
    for path in BOTH_PATHS:
        reply = anonymous.call("POST", path)
        assert reply.status_code == HTTP_UNAUTHORIZED, f"{path}: {reply.status_code} {reply.body}"
        assert reply.body["code"] == "UNAUTHORIZED", f"{path}: {reply.body}"
    assert not replay.stub.requests(mark), "a request without a session reached market-data"
    assert market_data_direct.call("GET", SOURCE_PATH).body["state"] == "running", "the replay was paused"
