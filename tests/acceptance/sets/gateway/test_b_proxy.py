"""Checks of the gateway set: the REST proxy to market-data and strategy-management.

The gateway forwards to the stubs of the set; what it answers is compared with what the stub answers to the
same request (design.md, gateway: "upstream 4xx problem bodies are passed through"; design-i3.md: the source
proxy). Moved parts:
- NC-I2-01: GET candles of GBPUSD with a session is 404 NOT_FOUND (old test:
  checks/test_i2_access.py::test_NC_I2_01, through the gateway as before; here also equal to market-data's
  answer).
- NC-I2-02, gateway part: with a session, a start without instrument and with an extra field timeframe is 400
  VALIDATION_FAILED, with GBPUSD 404 NOT_FOUND, strategy-management's answer relayed unchanged; no run is
  started (old test: checks/test_i2_access.py::test_NC_I2_02; strategy-management's own part is in its set).
- NC-I2-03, gateway part: the stop of an unknown run is 404 NOT_FOUND, strategy-management's answer relayed
  unchanged (old test: checks/test_i2_access.py::test_NC_I2_03).
- AC-I3-04, gateway part: GET /api/v1/source through the gateway equals market-data's answer, during a replay
  and after it finished (the old test read the source through web and the gateway; market-data's part is in
  its set).
- AC-I3-05, gateway part: the internal path /internal/v1/imported-candles is not served by the gateway, with
  or without a session, and nothing reaches market-data (old test: checks/test_i3_replay.py::test_AC_I3_05
  `_internal_path_is_not_public`; web and the published ports stay in the system set).
"""

from __future__ import annotations

import uuid

import httpx
import pytest

from acceptance.gatewayset import ProblemRelay
from acceptance.rest import GatewayApi
from acceptance.stubclient import StubClient

GATEWAY_URL = "http://gateway:8080"
INSTRUMENT = "EURUSD"
UNSERVED_INSTRUMENT = "GBPUSD"
CANDLES_PATH = "/api/v1/candles"
SOURCE_PATH = "/api/v1/source"
RUNS_PATH = "/api/v1/runs"
LATEST_PATH = "/api/v1/runs/latest"
IMPORTED_PATH = "/internal/v1/imported-candles"
FIXTURE_FIRST = "2025-03-07T20:00:00Z"
FIXTURE_LAST = "2025-03-11T14:00:00Z"
REPLAY_CURSOR = "2025-03-10T04:05:00Z"
REQUEST_TIMEOUT_S = 10.0
HTTP_OK = 200
HTTP_ACCEPTED = 202
SESSION_COOKIE = "ta_session"


@pytest.mark.kind("behaviour")
def test_NC_I2_01_candles_of_an_unserved_instrument_are_not_found(
    api: GatewayApi, market_data_direct: GatewayApi
) -> None:
    """GET candles of GBPUSD is 404 NOT_FOUND, market-data's answer relayed unchanged."""
    params = {"instrument": UNSERVED_INSTRUMENT, "timeframe": "M1"}
    reply = api.call("GET", CANDLES_PATH, params=params)
    assert (reply.status_code, reply.body["code"]) == (404, "NOT_FOUND"), reply.body
    ProblemRelay.assert_relayed(reply, market_data_direct.call("GET", CANDLES_PATH, params=params), "GBPUSD")


@pytest.mark.kind("behaviour")
def test_NC_I2_02_invalid_start_requests_are_refused_through_the_gateway(
    api: GatewayApi, management_direct: GatewayApi, stubs: dict[str, StubClient]
) -> None:
    """Missing instrument and an extra field are 400; GBPUSD is 404 as strategy-management answers it."""
    management = stubs["strategy-management"]
    mark = management.request_count()
    missing = api.call("POST", RUNS_PATH, json_body={})
    extra = api.call("POST", RUNS_PATH, json_body={"instrument": INSTRUMENT, "timeframe": "M1"})
    unserved = api.call("POST", RUNS_PATH, json_body={"instrument": UNSERVED_INSTRUMENT})
    assert (missing.status_code, missing.body["code"]) == (400, "VALIDATION_FAILED"), missing.body
    assert (extra.status_code, extra.body["code"]) == (400, "VALIDATION_FAILED"), extra.body
    assert (unserved.status_code, unserved.body["code"]) == (404, "NOT_FOUND"), unserved.body
    direct = management_direct.call("POST", RUNS_PATH, json_body={"instrument": UNSERVED_INSTRUMENT})
    ProblemRelay.assert_relayed(unserved, direct, "start on GBPUSD")
    started = [
        r for r in management.requests(mark) if r["operation"] == "startRun" and r["status"] == HTTP_ACCEPTED
    ]
    assert not started, f"a run was started: {started}"
    latest = api.call("GET", LATEST_PATH)
    assert latest.status_code == HTTP_OK and latest.body["run"] is None, latest.body


@pytest.mark.kind("behaviour")
def test_NC_I2_03_stop_of_an_unknown_run_is_not_found_through_the_gateway(
    api: GatewayApi, management_direct: GatewayApi
) -> None:
    """Stopping a run that does not exist is 404 NOT_FOUND, strategy-management's answer relayed unchanged."""
    path = f"{RUNS_PATH}/{uuid.uuid4()}/stop"
    reply = api.call("POST", path)
    assert (reply.status_code, reply.body["code"]) == (404, "NOT_FOUND"), reply.body
    ProblemRelay.assert_relayed(reply, management_direct.call("POST", path), "stop of an unknown run")


@pytest.mark.kind("behaviour")
def test_AC_I3_04_source_is_relayed_unchanged(
    api: GatewayApi, market_data_direct: GatewayApi, stubs: dict[str, StubClient]
) -> None:
    """GET /api/v1/source through the gateway equals market-data's answer while running and after finished."""
    market_data = stubs["market-data"]
    try:
        for state, cursor in (("running", REPLAY_CURSOR), ("finished", None)):
            body = {"state": state} if cursor is None else {"state": state, "cursor_time": cursor}
            market_data.control("replay", INSTRUMENT, body)
            mark = market_data.request_count()
            relayed = api.call("GET", SOURCE_PATH)
            assert relayed.status_code == HTTP_OK, relayed.body
            forwarded = [r for r in market_data.requests(mark) if r["operation"] == "getSource"]
            assert len(forwarded) == 1, f"{state}: the gateway forwarded {len(forwarded)} source requests"
            direct = market_data_direct.call("GET", SOURCE_PATH)
            assert relayed.body == direct.body, f"{state}: gateway {relayed.body}, market-data {direct.body}"
            assert relayed.body["state"] == state, relayed.body
    finally:
        market_data.control("replay", INSTRUMENT, {"state": "finished"})


@pytest.mark.kind("behaviour")
def test_AC_I3_05_internal_path_is_not_served_by_the_gateway(
    api: GatewayApi, stubs: dict[str, StubClient]
) -> None:
    """/internal/v1/imported-candles is not served through the gateway, with or without a session."""
    market_data = stubs["market-data"]
    mark = market_data.request_count()
    query = {"instrument": INSTRUMENT, "timeframe": "M1", "from": FIXTURE_FIRST, "to": FIXTURE_LAST}
    sessions: dict[str, dict[str, str]] = {
        "without a session": {},
        "with a session": {SESSION_COOKIE: str(api.cookie)},
    }
    for name, cookies in sessions.items():
        answer = httpx.get(
            f"{GATEWAY_URL}{IMPORTED_PATH}", params=query, cookies=cookies, timeout=REQUEST_TIMEOUT_S
        )
        serves_candles = "json" in answer.headers.get("content-type", "") and '"items"' in answer.text
        assert not serves_candles, f"{name}: the gateway serves {IMPORTED_PATH}: HTTP {answer.status_code}"
    internal = [r for r in market_data.requests(mark) if str(r["path"]).startswith("/internal")]
    assert not internal, f"the gateway forwarded internal requests: {internal}"
