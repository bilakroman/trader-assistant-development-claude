"""Session, access and request-validation checks: AC-I2-02, 03, 04, NC-I2-01, 02, 03, 08."""

from __future__ import annotations

import time
import uuid
from pathlib import Path

import yaml

from acceptance.account import ThrowawayAccount
from acceptance.bridge import HostBridge
from acceptance.browser import BrowserSession
from acceptance.config import Settings
from acceptance.contracts import ContractValidator
from acceptance.history import HistoryQuery
from acceptance.observability import AuditLog, GrafanaClient
from acceptance.polling import Poller
from acceptance.rest import GatewayApi
from acceptance.runs import RunApi
from acceptance.websocket import WebSocketHandshake, WebSocketSession

PAGE_LOAD_BUDGET_S = 10.0
HISTORY_CANDLES = 300
PROBLEM_MEDIA_TYPE = "application/problem+json"
LOG_WAIT_S = 90.0
LOG_WINDOW_S = 900.0
IDLE_TIMEOUT_S = 60
KEEP_OPEN_S = 150.0
CLOSED_WAIT_S = 70.0
BRIDGE_TIMEOUT_S = 240.0
AUTH_EXEMPT = {("POST", "/api/v1/session"), ("DELETE", "/api/v1/session")}
INVALID_FRAMES = ("this is not json", '{"hello": "world"}', '{"action": "explode", "subscription": {}}')
FRAME_WAIT_S = 0.5
FRAME_TIMEOUT_S = 5.0


def _documented_calls(contracts_dir: Path) -> list[tuple[str, str]]:
    """(method, path with a random run id) of every /api operation of gateway.openapi.yaml."""
    document = yaml.safe_load(
        (contracts_dir / "openapi" / "gateway.openapi.yaml").read_text(encoding="utf-8")
    )
    calls = []
    for path, operations in document["paths"].items():
        if not path.startswith("/api"):
            continue
        for method in operations:
            if (method.upper(), path) not in AUTH_EXEMPT:
                calls.append((method.upper(), path.replace("{run_id}", str(uuid.uuid4()))))
    return calls


def test_AC_I2_02(settings: Settings, validator: ContractValidator, anonymous_api: GatewayApi) -> None:
    """Without a session only the login form is shown; every /api call is 401 UNAUTHORIZED; /ws is 401."""
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page(logged_in=False)
        page.open()
        state = page.wait_for(lambda s: s.login_form_visible, PAGE_LOAD_BUDGET_S, "the login form")
        assert not state.chart_present and not state.logout_visible, f"more than the login form: {state}"
        page.traffic.verify()
    calls = _documented_calls(settings.contracts_dir)
    assert len(calls) >= 6, f"too few documented operations: {calls}"
    for method, path in calls:
        body = {"instrument": "EURUSD"} if (method, path) == ("POST", "/api/v1/runs") else None
        reply = anonymous_api.call(
            method,
            path,
            params={"instrument": "EURUSD", "timeframe": "M1"} if "candles" in path else None,
            json_body=body,
        )
        assert reply.status_code == 401, f"{method} {path}: {reply.status_code}"
        assert reply.content_type.startswith(PROBLEM_MEDIA_TYPE), f"{method} {path}: {reply.content_type}"
        assert reply.body["code"] == "UNAUTHORIZED", f"{method} {path}: {reply.body}"
    assert WebSocketHandshake.refusal_status(settings.websocket_url) == 401, (
        "the upgrade was not answered 401"
    )


def test_AC_I2_03(
    settings: Settings,
    validator: ContractValidator,
    account: ThrowawayAccount,
    grafana: GrafanaClient,
) -> None:
    """Correct login shows the M1 chart within 10 s with a hardened cookie; a wrong one shows login-error."""
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page(logged_in=False)
        page.open()
        page.wait_for(lambda s: s.login_form_visible, PAGE_LOAD_BUDGET_S, "the login form")
        page.log_in(account)
        page.wait_for(
            lambda s: (
                s.chart_timeframe == "M1"
                and s.candle_count >= HISTORY_CANDLES
                and s.synthetic_label_visible
                and s.connection_status == "connected"
            ),
            PAGE_LOAD_BUDGET_S,
            "the M1 chart with 300 candles, the synthetic label and 'connected'",
        )
        cookies = [c for c in page.cookies() if c["name"] == "ta_session"]
        assert len(cookies) == 1, f"session cookies: {cookies}"
        assert cookies[0]["httpOnly"] is True, cookies[0]
        assert cookies[0]["sameSite"] == "Strict", cookies[0]
        page.traffic.verify()

        wrong = browser.new_chart_page(logged_in=False)
        wrong.open()
        wrong.wait_for(lambda s: s.login_form_visible, PAGE_LOAD_BUDGET_S, "the login form")
        wrong.log_in(account, account.wrong_password)
        wrong.wait_for(lambda s: s.login_error_visible, PAGE_LOAD_BUDGET_S, "login-error")
        assert not [c for c in wrong.cookies() if c["name"] == "ta_session"], (
            "a cookie was set for a wrong password"
        )
        assert not wrong.state().chart_present
        wrong.traffic.verify()
    audit = AuditLog(grafana)
    Poller(2.0).until(
        lambda: audit.entries("login_failed", account.username, LOG_WINDOW_S) or None,
        LOG_WAIT_S,
        "a login_failed audit line in Loki",
    )
    assert not audit.mentions(account.wrong_password, LOG_WINDOW_S), "the wrong password was logged"


def test_NC_I2_01(api: GatewayApi) -> None:
    """GET candles of GBPUSD is 404 NOT_FOUND."""
    reply = api.call("GET", "/api/v1/candles", params={"instrument": "GBPUSD", "timeframe": "M1"})
    assert reply.status_code == 404, reply.body
    assert reply.body["code"] == "NOT_FOUND", reply.body


def test_NC_I2_02(api: GatewayApi, runs: RunApi) -> None:
    """Start requests without instrument or with an extra field are 400; an unserved instrument is 404."""
    try:
        missing = api.call("POST", "/api/v1/runs", json_body={})
        extra = api.call("POST", "/api/v1/runs", json_body={"instrument": "EURUSD", "timeframe": "M1"})
        unserved = api.call("POST", "/api/v1/runs", json_body={"instrument": "GBPUSD"})
        assert (missing.status_code, missing.body["code"]) == (400, "VALIDATION_FAILED"), missing.body
        assert (extra.status_code, extra.body["code"]) == (400, "VALIDATION_FAILED"), extra.body
        assert (unserved.status_code, unserved.body["code"]) == (404, "NOT_FOUND"), unserved.body
    finally:
        runs.ensure_stopped()


def test_NC_I2_03(api: GatewayApi) -> None:
    """Stopping a run that does not exist is 404 NOT_FOUND."""
    reply = api.call("POST", f"/api/v1/runs/{uuid.uuid4()}/stop")
    assert reply.status_code == 404, reply.body
    assert reply.body["code"] == "NOT_FOUND", reply.body


def test_NC_I2_08(
    settings: Settings, validator: ContractValidator, api: GatewayApi, history: HistoryQuery
) -> None:
    """Invalid frames are answered with an error frame and the connection stays open."""
    with WebSocketSession(settings.websocket_url, validator, "ws:nc08", cookie=api.cookie) as socket:
        for text in INVALID_FRAMES:
            socket.send_unvalidated(text)
            frame = Poller(0.05).until(
                lambda: socket.receive(FRAME_WAIT_S), FRAME_TIMEOUT_S, f"an answer to {text!r}"
            )
            assert frame.type == "error", f"{text!r} was answered with {frame.message}"
        assert socket.is_alive(), "the connection did not stay open"
        socket.subscribe("candles", history.instrument, history.timeframe)
        answer = Poller(0.05).until(
            lambda: socket.receive(FRAME_WAIT_S), FRAME_TIMEOUT_S, "the subscribed frame"
        )
        assert answer.type == "subscribed", answer.message


def test_AC_I2_04(
    settings: Settings,
    validator: ContractValidator,
    account: ThrowawayAccount,
    grafana: GrafanaClient,
    bridge: HostBridge,
    history: HistoryQuery,
) -> None:
    """Idle timeout 60 s: an open page keeps its session; a closed page loses it; logout ends everything."""
    audit = AuditLog(grafana)
    bridge.request("idle60-set", BRIDGE_TIMEOUT_S)
    try:
        with BrowserSession(settings.web_url, validator) as browser:
            # (a) a page without any action for 150 s stays on the chart and REST still answers 200.
            page = browser.new_chart_page()
            page.open()
            page.wait_for(
                lambda s: s.chart_present and s.connection_status == "connected",
                PAGE_LOAD_BUDGET_S,
                "the chart",
            )
            cookie = page.session_cookie_value()
            deadline = time.monotonic() + KEEP_OPEN_S
            while time.monotonic() < deadline:
                state = page.state()
                assert state.chart_present and not state.login_form_visible, (
                    f"the page left the chart: {state}"
                )
                time.sleep(5.0)
            api = GatewayApi(settings.web_url, validator, "rest:web", cookie)
            assert api.call("GET", "/api/v1/session").status_code == 200, (
                "REST refused the session after 150 s"
            )
            page.traffic.verify()
            # (b) close the page, wait 70 s, open it again.
            page.close()
            time.sleep(CLOSED_WAIT_S)
            again = browser.new_chart_page(logged_in=False, session_cookie=cookie)
            again.open()
            again.wait_for(lambda s: s.login_form_visible, PAGE_LOAD_BUDGET_S, "the login form after expiry")
            assert api.call("GET", "/api/v1/session").status_code == 401, "the old cookie still works"
            Poller(2.0).until(
                lambda: audit.entries("session_expired", account.username, LOG_WINDOW_S) or None,
                LOG_WAIT_S,
                "a session_expired audit line",
            )
            again.close()
            # (c) log in and press logout.
            third = browser.new_chart_page(logged_in=False)
            third.open()
            third.wait_for(lambda s: s.login_form_visible, PAGE_LOAD_BUDGET_S, "the login form")
            third.log_in(account)
            third.wait_for(
                lambda s: s.chart_present and s.connection_status == "connected",
                PAGE_LOAD_BUDGET_S,
                "the chart",
            )
            live_cookie = third.session_cookie_value()
            with WebSocketSession(settings.websocket_url, validator, "ws:ac04", cookie=live_cookie) as socket:
                socket.subscribe("candles", history.instrument, history.timeframe)
                third.click("logout")
                third.wait_for(
                    lambda s: s.login_form_visible, PAGE_LOAD_BUDGET_S, "the login form after logout"
                )
                assert (
                    GatewayApi(settings.web_url, validator, "rest:web", live_cookie)
                    .call("GET", "/api/v1/session")
                    .status_code
                    == 401
                )
                assert socket.wait_closed(15.0) == 4401, "the WebSocket was not closed with 4401"
            Poller(2.0).until(
                lambda: audit.entries("logout", account.username, LOG_WINDOW_S) or None,
                LOG_WAIT_S,
                "a logout audit line",
            )
            third.traffic.verify()
    finally:
        bridge.request("idle60-restore", BRIDGE_TIMEOUT_S)
