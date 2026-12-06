"""Login, session and logout on the page: the page parts of AC-I2-02, AC-I2-03 and AC-I2-04.

The gateway parts (401 sweep, cookie attributes, audit lines, the idle timeout itself) are in the gateway set.
Here the stub gateway answers web from the generator scenario; it accepts only the run's throwaway account and
reports the idle timeout of AC-I2-04 (60 s).
"""

from __future__ import annotations

import time

import pytest

from acceptance.account import ThrowawayAccount
from acceptance.browser import BrowserSession, PageState
from acceptance.setconfig import SetSettings
from acceptance.webset import LOGOUT_OPERATION, StubGateway

PAGE_LOAD_BUDGET_S = 10.0
HISTORY_CANDLES = 300
KEEP_OPEN_S = 150.0
KEEP_OPEN_POLL_S = 5.0
SESSION_COOKIE = "ta_session"


def _chart_ready(state: PageState) -> bool:
    return state.chart_present and state.connection_status == "connected"


@pytest.mark.kind("behaviour")
def test_AC_I2_02_without_a_session_only_the_login_form_is_shown(
    browser: BrowserSession, gateway: StubGateway
) -> None:
    """Without a session the page shows only `login-form`; no data request of web succeeds."""
    gateway.generator()
    mark = gateway.mark()
    page = browser.new_chart_page(logged_in=False)
    page.open()
    state = page.wait_for(lambda s: s.login_form_visible, PAGE_LOAD_BUDGET_S, "the login form")
    assert not state.chart_present and not state.logout_visible, f"more than the login form: {state}"
    time.sleep(1.0)
    shown = page.state()
    assert shown.login_form_visible and not shown.chart_present, f"the page left the login form: {shown}"
    succeeded = gateway.calls_since(mark).successful_data()
    assert not succeeded, f"data reached the page without a session: {[c.operation for c in succeeded]}"
    page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I2_03_login_shows_the_m1_chart_and_a_wrong_password_the_error(
    browser: BrowserSession, gateway: StubGateway, account: ThrowawayAccount, set_settings: SetSettings
) -> None:
    """Correct login: within 10 s the M1 chart, 300 candles, synthetic label, connected; wrong: error."""
    gateway.generator()
    gateway.feed(set_settings.candle_interval_ms)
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
    page.traffic.verify()

    wrong = browser.new_chart_page(logged_in=False)
    wrong.open()
    wrong.wait_for(lambda s: s.login_form_visible, PAGE_LOAD_BUDGET_S, "the login form")
    wrong.log_in(account, account.wrong_password)
    wrong.wait_for(lambda s: s.login_error_visible, PAGE_LOAD_BUDGET_S, "login-error")
    assert not [c for c in wrong.cookies() if c["name"] == SESSION_COOKIE], (
        "a cookie was set for a wrong password"
    )
    assert not wrong.state().chart_present, "the chart is shown after a wrong password"
    wrong.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I2_04_page_keeps_the_chart_shows_the_login_after_expiry_and_logout(
    browser: BrowserSession, gateway: StubGateway, account: ThrowawayAccount, set_settings: SetSettings
) -> None:
    """(a) 150 s without action: the chart stays; (b) expired session: login-form; (c) logout: login-form."""
    gateway.generator()
    gateway.feed(set_settings.candle_interval_ms)
    mark = gateway.mark()
    # (a) the page stays on the chart for 150 s without any action (the session reports 60 s idle timeout).
    page = browser.new_chart_page()
    page.open()
    page.wait_for(_chart_ready, PAGE_LOAD_BUDGET_S, "the chart")
    cookie = page.session_cookie_value()
    deadline = time.monotonic() + KEEP_OPEN_S
    while time.monotonic() < deadline:
        state = page.state()
        assert state.chart_present and not state.login_form_visible, f"the page left the chart: {state}"
        time.sleep(KEEP_OPEN_POLL_S)
    assert not gateway.calls_since(mark).operation(LOGOUT_OPERATION), "the page logged out by itself"
    page.traffic.verify()
    # (b) the page is closed, the session expires, the page is opened again with the old cookie.
    page.close()
    gateway.expire_sessions()
    again = browser.new_chart_page(logged_in=False, session_cookie=cookie)
    again.open()
    again.wait_for(lambda s: s.login_form_visible, PAGE_LOAD_BUDGET_S, "the login form after expiry")
    assert not again.state().chart_present, "the chart is shown with an expired session"
    again.traffic.verify()
    again.close()
    # (c) log in on the form and press logout.
    third = browser.new_chart_page(logged_in=False)
    third.open()
    third.wait_for(lambda s: s.login_form_visible, PAGE_LOAD_BUDGET_S, "the login form")
    third.log_in(account)
    third.wait_for(_chart_ready, PAGE_LOAD_BUDGET_S, "the chart")
    before_logout = gateway.mark()
    third.click("logout")
    third.wait_for(lambda s: s.login_form_visible, PAGE_LOAD_BUDGET_S, "the login form after logout")
    gateway.wait_call(before_logout, LOGOUT_OPERATION)
    shown = third.state()
    assert not shown.chart_present and not shown.logout_visible, f"the chart is still shown: {shown}"
    third.traffic.verify()
