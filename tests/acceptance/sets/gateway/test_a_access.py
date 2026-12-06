"""Checks of the gateway set: sessions and access (docs/design-i4.md, "Where the existing checks go").

The checks call the gateway directly; the page parts of each check (login form, chart, logout button) stay in
the web set. Audit lines are read from the gateway's container log instead of Loki (a service set has no
Loki), as the strategy-execution set reads its error lines. Moved parts:
- AC-I2-02, gateway part: without a session every /api operation of gateway.openapi.yaml except login and
  logout answers 401 UNAUTHORIZED problem+json and the /ws upgrade is answered 401 (old test:
  checks/test_i2_access.py::test_AC_I2_02, same operations and the same request bodies).
- AC-I2-03, gateway part: the login sets the ta_session cookie HttpOnly and SameSite=Strict; a wrong password
  sets no cookie and writes a login_failed audit line that does not contain the password (old test:
  checks/test_i2_access.py::test_AC_I2_03).
- AC-I2-04, session part: idle timeout 60 s (the set's configuration); (a) a session with an open WebSocket
  and no other action for 150 s is kept (REST 200 afterwards); (b) 70 s after its last connection closed the
  session has expired (REST and the /ws upgrade 401) and a session_expired audit line is written; (c) logout:
  REST 401, the open WebSocket closed with 4401, a logout audit line (old test:
  checks/test_i2_access.py::test_AC_I2_04).
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from dataclasses import dataclass

import pytest

from acceptance.account import ThrowawayAccount
from acceptance.contracts import ContractValidator
from acceptance.gatewayset import GatewayLogReader, GatewayOperations
from acceptance.polling import Poller
from acceptance.rest import GatewayApi
from acceptance.setconfig import SetSettings
from acceptance.stubclient import StubClient
from acceptance.websocket import WebSocketHandshake, WebSocketSession

WEBSOCKET_URL = "ws://gateway:8080/ws"
INSTRUMENT = "EURUSD"
SESSION_PATH = "/api/v1/session"
RUNS_PATH = "/api/v1/runs"
PROBLEM_MEDIA_TYPE = "application/problem+json"
SESSION_COOKIE = "ta_session"
MINIMUM_OPERATIONS = 6
LOG_WAIT_S = 90.0
LOG_POLL_S = 2.0
KEEP_OPEN_S = 150.0
KEEP_OPEN_SLICE_S = 5.0
CLOSED_WAIT_S = 70.0
CLOSE_WAIT_S = 15.0
SESSION_ENDED = 4401
HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_UNAUTHORIZED = 401


@dataclass(frozen=True)
class CookieAttributes:
    """The name, value and attributes of the cookie of a Set-Cookie header."""

    name: str
    value: str
    flags: Mapping[str, str]

    @classmethod
    def parse(cls, set_cookie: str) -> CookieAttributes:
        """Parse the header value (one cookie); an empty header gives an empty name."""
        parts = [part.strip() for part in set_cookie.split(";") if part.strip()]
        name, _, value = parts[0].partition("=") if parts else ("", "", "")
        flags = {part.split("=", 1)[0].lower(): part.split("=", 1)[-1] for part in parts[1:]}
        return cls(name.strip(), value.strip(), flags)

    def sets_session(self) -> bool:
        """Whether the header gives the browser a ta_session cookie it keeps (set, not expired)."""
        return self.name == SESSION_COOKIE and self.value != "" and self.flags.get("max-age") != "0"


@pytest.mark.kind("behaviour")
def test_AC_I2_02_without_a_session_every_operation_and_the_upgrade_are_refused(
    set_settings: SetSettings, anonymous: GatewayApi, stubs: dict[str, StubClient]
) -> None:
    """Every /api operation except login and logout is 401 UNAUTHORIZED problem+json; /ws is refused 401."""
    marks = {role: client.request_count() for role, client in stubs.items()}
    calls = GatewayOperations(set_settings.contracts_dir).protected()
    assert len(calls) >= MINIMUM_OPERATIONS, f"too few documented operations: {calls}"
    for method, path in calls:
        body = {"instrument": INSTRUMENT} if (method, path) == ("POST", RUNS_PATH) else None
        reply = anonymous.call(
            method,
            path,
            params={"instrument": INSTRUMENT, "timeframe": "M1"} if "candles" in path else None,
            json_body=body,
        )
        assert reply.status_code == HTTP_UNAUTHORIZED, f"{method} {path}: {reply.status_code}"
        assert reply.content_type.startswith(PROBLEM_MEDIA_TYPE), f"{method} {path}: {reply.content_type}"
        assert reply.body["code"] == "UNAUTHORIZED", f"{method} {path}: {reply.body}"
    assert WebSocketHandshake.refusal_status(WEBSOCKET_URL) == HTTP_UNAUTHORIZED, (
        "the upgrade was not answered 401"
    )
    forwarded = {role: client.requests(marks[role]) for role, client in stubs.items()}
    assert not any(forwarded.values()), f"requests without a session reached the services: {forwarded}"


@pytest.mark.kind("behaviour")
def test_AC_I2_03_login_sets_a_hardened_cookie_and_a_wrong_password_none(
    validator: ContractValidator,
    anonymous: GatewayApi,
    account: ThrowawayAccount,
    gateway_log: GatewayLogReader,
) -> None:
    """The login sets ta_session HttpOnly SameSite=Strict; a wrong password sets none and is audited."""
    login = anonymous.login(account)
    assert login.status_code == HTTP_OK, login.body
    cookie = CookieAttributes.parse(login.set_cookie)
    assert cookie.sets_session(), f"no session cookie: {login.set_cookie!r}"
    assert "httponly" in cookie.flags, f"not HttpOnly: {login.set_cookie!r}"
    assert cookie.flags.get("samesite") == "Strict", f"not SameSite=Strict: {login.set_cookie!r}"
    assert anonymous.call("GET", SESSION_PATH).status_code == HTTP_OK, "the new session is refused"

    wrong_client = anonymous.with_cookie(None)
    wrong = wrong_client.login(account, account.wrong_password)
    assert wrong.status_code == HTTP_UNAUTHORIZED, wrong.body
    assert wrong.body["code"] == "UNAUTHORIZED", wrong.body
    assert not CookieAttributes.parse(wrong.set_cookie).sets_session(), (
        f"a cookie was set for a wrong password: {wrong.set_cookie!r}"
    )
    log = Poller(LOG_POLL_S).until(
        lambda: found if (found := gateway_log.read()).audit("login_failed", account.username) else None,
        LOG_WAIT_S,
        "a login_failed audit line",
    )
    assert not log.mentions(account.wrong_password), "the wrong password was logged"


@pytest.mark.kind("behaviour")
def test_AC_I2_04_idle_timeout_open_connection_expiry_and_logout(
    validator: ContractValidator,
    anonymous: GatewayApi,
    account: ThrowawayAccount,
    gateway_log: GatewayLogReader,
) -> None:
    """Idle timeout 60 s: an open connection keeps the session; without one it expires; logout ends it."""
    # (a) a session with an open WebSocket and no other action for 150 s stays valid.
    kept = anonymous.with_cookie(None)
    assert kept.login(account).status_code == HTTP_OK
    with WebSocketSession(WEBSOCKET_URL, validator, "ws:ac04-kept", cookie=kept.cookie) as socket:
        socket.subscribe("runs")
        deadline = time.monotonic() + KEEP_OPEN_S
        while time.monotonic() < deadline:
            socket.receive(min(KEEP_OPEN_SLICE_S, max(deadline - time.monotonic(), 0.1)))
        assert kept.call("GET", SESSION_PATH).status_code == HTTP_OK, "REST refused the session after 150 s"
    # (b) 70 s after its last connection closed, the session has expired.
    time.sleep(CLOSED_WAIT_S)
    assert kept.call("GET", SESSION_PATH).status_code == HTTP_UNAUTHORIZED, "the old cookie still works"
    assert WebSocketHandshake.refusal_status(WEBSOCKET_URL, kept.cookie) == HTTP_UNAUTHORIZED, (
        "the upgrade with the expired session was not refused 401"
    )
    Poller(LOG_POLL_S).until(
        lambda: True if gateway_log.read().audit("session_expired", account.username) else None,
        LOG_WAIT_S,
        "a session_expired audit line",
    )
    # (c) logout ends the session and closes its WebSocket with 4401.
    live = anonymous.with_cookie(None)
    assert live.login(account).status_code == HTTP_OK
    with WebSocketSession(WEBSOCKET_URL, validator, "ws:ac04-logout", cookie=live.cookie) as socket:
        socket.subscribe("candles", INSTRUMENT, "M1")
        assert live.call("DELETE", SESSION_PATH).status_code == HTTP_NO_CONTENT
        assert live.call("GET", SESSION_PATH).status_code == HTTP_UNAUTHORIZED, "REST still answers"
        assert socket.wait_closed(CLOSE_WAIT_S) == SESSION_ENDED, "the WebSocket was not closed with 4401"
    Poller(LOG_POLL_S).until(
        lambda: True if gateway_log.read().audit("logout", account.username) else None,
        LOG_WAIT_S,
        "a logout audit line",
    )
