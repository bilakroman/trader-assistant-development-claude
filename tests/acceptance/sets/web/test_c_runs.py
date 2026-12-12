"""Runs and markers on the page: the page parts of AC-I2-06, AC-I2-07, AC-I2-08 (with the superseded
AC-I1-05), AC-I2-20 and NC-I2-04.

The stub gateway plays strategy-management (a start creates a `starting` run, a stop makes it `stopping`; the
check reports what the executor would: `running`, `stopped`, `failed`) and strategy-execution with strategy-
outcomes (the oracle's every-fifth-candle events of a running run, published when their M5 candle closes,
stored for REST). The generator scenario is published faster than T here (one row every 400 ms), so that an
event comes every 10 s; the run checks do not depend on T.
"""

from __future__ import annotations

import time

import pytest

from acceptance.browser import BrowserSession, ChartPage, PageState
from acceptance.markers import ExpectedMarkers, MarkerAssertions
from acceptance.setconfig import SetSettings
from acceptance.webset import ShownEvents, StubGateway

PAGE_LOAD_BUDGET_S = 10.0
HISTORY_CANDLES = 300
STATE_TIMEOUT_S = 10.0
EVENT_WAIT_S = 60.0
NEW_RUN_TIMEOUT_S = 30.0
RUN_ROW_INTERVAL_MS = 400
M1_PER_M5 = 5
NEXT_MARKER_CANDLES = 5
MARKER_WAIT_S = 90.0
SWITCH_SETTLE_S = 1.0
STRATEGY_TIMEFRAME = "M5"
# The chart is on M5 before these switches: M5 -> M15 -> M1 -> M5.
SWITCHES = ("M15", "M1", "M5")
CYCLE = ("M15", "M1", "M5")


def _markers_are_stored(state: PageState, gateway: StubGateway, run_id: str) -> bool:
    shown = ShownEvents(gateway.stored_events(run_id))
    return list(state.marker_times) == shown.times(state.chart_timeframe) and list(
        state.marker_labels
    ) == shown.labels(state.chart_timeframe)


def _open(browser: BrowserSession) -> ChartPage:
    page = browser.new_chart_page()
    page.open()
    page.wait_for(
        lambda s: s.candle_count >= HISTORY_CANDLES and s.connection_status == "connected",
        PAGE_LOAD_BUDGET_S,
        "the chart",
    )
    return page


def _markers_equal(page: ChartPage, gateway: StubGateway, run_id: str, description: str) -> PageState:
    return page.wait_for(lambda s: _markers_are_stored(s, gateway, run_id), STATE_TIMEOUT_S, description)


@pytest.mark.kind("behaviour")
def test_AC_I2_06_run_start_on_the_page_shows_the_run_and_its_markers(
    browser: BrowserSession, gateway: StubGateway
) -> None:
    """`run-start`: starting -> running within 10 s, start disabled, M5 events subscribed, markers listed."""
    gateway.generator()
    gateway.feed(RUN_ROW_INTERVAL_MS)
    page = _open(browser)
    mark = gateway.mark()
    clicked = time.monotonic()
    page.click("run-start")
    start = gateway.wait_call(mark, "startRun")
    assert start.body == {"instrument": "EURUSD"}, f"the start request: {start.body}"
    starting = page.wait_for(lambda s: s.run_state in ("starting", "running"), STATE_TIMEOUT_S, "starting")
    assert page.state().start_disabled, "run-start is not disabled while the run is active"
    run_id = starting.run_id
    gateway.run_state(run_id, "running")
    page.wait_for(lambda s: s.run_state == "running" and s.run_id == run_id, STATE_TIMEOUT_S, "running")
    assert time.monotonic() - clicked <= STATE_TIMEOUT_S, "the run needed more than 10 s to show 'running'"
    assert page.state().start_disabled, "run-start is not disabled while the run runs"
    subscribed = gateway.calls_since(0).subscriptions("strategy_events")
    assert subscribed and subscribed[-1]["timeframe"] == STRATEGY_TIMEFRAME, (
        f"the page does not follow the run's events on M5 (D-047): {subscribed}"
    )
    MarkerAssertions.select(page, STRATEGY_TIMEFRAME)
    gateway.wait_events(run_id, 2, EVENT_WAIT_S)
    shown = _markers_equal(page, gateway, run_id, "marker-times equal to the events")
    assert len(shown.marker_times) >= 2
    assert page.state().start_disabled
    page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I2_07_run_stop_keeps_the_markers_and_the_next_run_starts_clean(
    browser: BrowserSession, gateway: StubGateway, set_settings: SetSettings
) -> None:
    """`run-stop`: stopping -> stopped within 10 s, markers kept; the next run shows only its own markers."""
    gateway.generator()
    gateway.feed(RUN_ROW_INTERVAL_MS)
    old_id = gateway.running_run()
    gateway.wait_events(old_id, 1, EVENT_WAIT_S)
    page = _open(browser)
    page.wait_for(lambda s: s.run_id == old_id and s.run_state == "running", STATE_TIMEOUT_S, "the run")
    MarkerAssertions.select(page, STRATEGY_TIMEFRAME)
    mark = gateway.mark()
    clicked = time.monotonic()
    page.click("run-stop")
    gateway.wait_call(mark, "stopRun")
    page.wait_for(lambda s: s.run_state in ("stopping", "stopped"), STATE_TIMEOUT_S, "stopping")
    gateway.run_state(old_id, "stopped", "user_request")
    page.wait_for(lambda s: s.run_state == "stopped", STATE_TIMEOUT_S, "stopped")
    assert time.monotonic() - clicked <= STATE_TIMEOUT_S, "the run needed more than 10 s to show 'stopped'"
    time.sleep(6 * set_settings.candle_interval_s)
    _markers_equal(page, gateway, old_id, "the stopped run's markers")
    page.click("run-start")
    started = page.wait_for(
        lambda s: s.run_id not in ("", old_id) and s.run_state in ("starting", "running"),
        STATE_TIMEOUT_S,
        "a new run",
    )
    assert started.marker_times == (), f"the new run shows old markers: {started.marker_times}"
    new_id = started.run_id
    gateway.run_state(new_id, "running")
    first = gateway.wait_events(new_id, 1, EVENT_WAIT_S)
    assert first[0]["sequence"] == 1, first[0]
    _markers_equal(page, gateway, new_id, "only its own markers")
    page.traffic.verify()


def _reload_restores_the_markers(page: ChartPage, gateway: StubGateway, run_id: str) -> None:
    """Reload: >= 300 candles, marker-times equal the stored events, no duplicates, a new marker follows."""
    page.reload()
    after = page.wait_for(
        lambda s: s.candle_count >= HISTORY_CANDLES and s.run_id == run_id and len(s.marker_times) >= 2,
        PAGE_LOAD_BUDGET_S,
        "markers after reload",
    )
    assert len(set(after.marker_times)) == len(after.marker_times), f"duplicates: {after.marker_times}"
    stored = _markers_equal(page, gateway, run_id, "markers equal to the stored events after reload")
    count = len(stored.marker_times)
    window_s = NEXT_MARKER_CANDLES * M1_PER_M5 * RUN_ROW_INTERVAL_MS / 1000.0 + 20.0
    page.wait_for(lambda s: len(s.marker_times) > count, window_s, "a new marker within five candles")
    _markers_equal(page, gateway, run_id, "markers equal to the stored events")


def _active_run_page(browser: BrowserSession, gateway: StubGateway) -> tuple[ChartPage, str]:
    gateway.generator()
    gateway.feed(RUN_ROW_INTERVAL_MS)
    run_id = gateway.running_run()
    gateway.wait_events(run_id, 2, EVENT_WAIT_S)
    page = _open(browser)
    MarkerAssertions.select(page, STRATEGY_TIMEFRAME)
    _markers_equal(page, gateway, run_id, "markers")
    return page, run_id


@pytest.mark.kind("behaviour")
def test_AC_I1_05_reload_restores_the_markers_of_the_active_run(
    browser: BrowserSession, gateway: StubGateway
) -> None:
    """Superseded by AC-I2-08 (D-044): a reload with >= 2 markers restores them; a new one follows."""
    page, run_id = _active_run_page(browser, gateway)
    _reload_restores_the_markers(page, gateway, run_id)
    page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I2_08_reload_restores_the_markers_of_the_active_and_the_stopped_run(
    browser: BrowserSession, gateway: StubGateway
) -> None:
    """A reload restores the markers of the active and of the stopped run without duplicates."""
    page, run_id = _active_run_page(browser, gateway)
    _reload_restores_the_markers(page, gateway, run_id)
    mark = gateway.mark()
    page.click("run-stop")
    gateway.wait_call(mark, "stopRun")
    gateway.run_state(run_id, "stopped", "user_request")
    page.wait_for(lambda s: s.run_state == "stopped", STATE_TIMEOUT_S, "stopped")
    page.reload()
    page.wait_for(
        lambda s: s.run_state == "stopped" and s.run_id == run_id and s.candle_count >= HISTORY_CANDLES,
        PAGE_LOAD_BUDGET_S,
        "the stopped run",
    )
    shown = _markers_equal(page, gateway, run_id, "markers equal to the stopped run's events")
    assert len(set(shown.marker_times)) == len(shown.marker_times), f"duplicates: {shown.marker_times}"
    page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I2_20_markers_across_timeframes_one_candles_request_per_switch(
    browser: BrowserSession, gateway: StubGateway, set_settings: SetSettings
) -> None:
    """M5 -> M15 -> M1 -> M5: markers equal the events, placed per D-046; one candles request per switch."""
    gateway.generator()
    gateway.feed(RUN_ROW_INTERVAL_MS)
    run_id = gateway.running_run()
    gateway.wait_events(run_id, 2, EVENT_WAIT_S)
    # From here on the rows come at T, so that the run's markers stay inside the 300 M1 candles of the chart.
    gateway.feed(set_settings.candle_interval_ms)
    page = _open(browser)
    MarkerAssertions.select(page, STRATEGY_TIMEFRAME)
    known = len(gateway.stored_events(run_id))
    page.wait_for(lambda s: len(s.marker_times) >= known, PAGE_LOAD_BUDGET_S, "the stored markers")
    position = 0
    published_during = False
    deadline = time.monotonic() + MARKER_WAIT_S
    while time.monotonic() < deadline and not (position >= len(SWITCHES) and published_during):
        timeframe = (
            SWITCHES[position] if position < len(SWITCHES) else CYCLE[(position - len(SWITCHES)) % len(CYCLE)]
        )
        mark = gateway.mark()
        MarkerAssertions.select(page, timeframe)
        gateway.wait_call(mark, "listCandles")
        time.sleep(SWITCH_SETTLE_S)
        calls = gateway.calls_since(mark)
        candles = calls.candles()
        assert len(candles) == 1 and candles[0].query_value("timeframe") == timeframe, (
            f"{timeframe}: candle requests: {calls.describe()}"
        )
        assert not calls.operation("listRunEvents"), f"{timeframe}: events were requested: {calls.describe()}"
        state = page.wait_for(
            lambda s: _markers_are_stored(s, gateway, run_id),
            STATE_TIMEOUT_S,
            f"{timeframe}: markers equal to the events the timeframe shows",
        )
        events = gateway.stored_events(run_id)
        expected_candles = [
            ExpectedMarkers.containing(moment, timeframe) for moment in ShownEvents(events).times(timeframe)
        ]
        assert list(state.marker_candle_times) == expected_candles, (
            f"{timeframe}: {state.marker_candle_times} != {expected_candles}"
        )
        # A new marker counts once it was seen on a chart that shows it (M5).
        published_during = published_during or (timeframe == STRATEGY_TIMEFRAME and len(events) > known)
        position += 1
    assert published_during, "no marker was published while the timeframe was switched"
    page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_NC_I2_04_failed_run_is_shown_with_its_markers_and_a_new_start_works(
    browser: BrowserSession, gateway: StubGateway
) -> None:
    """The run reported failed (process_exited): the page shows it, keeps its markers, a new start works."""
    gateway.generator()
    gateway.feed(RUN_ROW_INTERVAL_MS)
    run_id = gateway.running_run()
    gateway.wait_events(run_id, 1, EVENT_WAIT_S)
    page = _open(browser)
    MarkerAssertions.select(page, STRATEGY_TIMEFRAME)
    markers = page.wait_for(
        lambda s: s.run_state == "running" and len(s.marker_times) >= 1, STATE_TIMEOUT_S, "markers"
    ).marker_times
    gateway.run_state(run_id, "failed", "process_exited")
    failed = page.wait_for(lambda s: s.run_state == "failed", STATE_TIMEOUT_S, "the run to fail")
    assert failed.run_reason == "process_exited", failed.run_reason
    stored = ShownEvents(gateway.stored_events(run_id)).times(STRATEGY_TIMEFRAME)
    assert failed.marker_times == tuple(stored), "the markers changed"
    assert set(markers) <= set(failed.marker_times), "the markers disappeared"
    page.wait_for(lambda s: not s.start_disabled, STATE_TIMEOUT_S, "start enabled")
    mark = gateway.mark()
    page.click("run-start")
    gateway.wait_call(mark, "startRun")
    started = page.wait_for(
        lambda s: s.run_id not in ("", run_id) and s.run_state == "starting", STATE_TIMEOUT_S, "a new run"
    )
    gateway.run_state(started.run_id, "running")
    page.wait_for(
        lambda s: s.run_state == "running" and s.run_id == started.run_id,
        NEW_RUN_TIMEOUT_S,
        "a new run to run",
    )
    page.traffic.verify()
