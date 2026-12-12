"""The chart in generator mode: AC-I1-02, AC-I1-03, AC-I2-05, the page parts of AC-I2-10 and AC-I2-21.

The stub gateway publishes the generator scenario at T (four versions per M1 candle: the update interval of
web's configuration, T / 4) unless a check sets another pace.
"""

from __future__ import annotations

import time

import pytest

from acceptance.browser import BrowserSession, ChartPage, PageState
from acceptance.markers import MarkerAssertions
from acceptance.pagesync import ChartSync, ReloadedHistory
from acceptance.setconfig import SetSettings
from acceptance.webset import ConnectionWatch, ShownEvents, StubGateway

PAGE_LOAD_BUDGET_S = 10.0
HISTORY_CANDLES = 300
H1_HISTORY_CANDLES = 60
SAMPLE_INTERVAL_S = 0.1
WATCH_INTERVALS = 6
MIN_CLOSE_CHANGES = 2
MIN_NEW_CANDLES = 4
M1_PER_M5 = 5
M1_WATCH_INTERVALS = 4
UPDATES_PER_CANDLE = 4
DELAYED_AFTER_UPDATES = 4
FRESH_AFTER_RESTART_S = 20.0
MARKERS_ERROR_BUDGET_S = PAGE_LOAD_BUDGET_S + 20.0
MARKERS_RECOVERY_S = 60.0
EVENT_WAIT_S = 90.0
STATE_TIMEOUT_S = 10.0
EQUAL_TO_REST_TIMEOUT_S = 15.0
RUN_ROW_INTERVAL_MS = 400
GOING_AWAY = 1001
BUFFER_OVERFLOW = 1013
KYIV_NAMES = ("Europe/Kyiv", "Europe/Kiev")  # D-052; the axis labels are checked manually (D-051)
MARKERS_OPERATION = "listRunEvents"
# The chart timeframe of the run's events (M5): the only one that shows them (ws-protocol.md, visibility).
MARKER_TIMEFRAME = "M5"


def _open(browser: BrowserSession, minimum: int = HISTORY_CANDLES) -> ChartPage:
    page = browser.new_chart_page()
    page.open()
    page.wait_for(
        lambda s: s.candle_count >= minimum and s.connection_status == "connected",
        PAGE_LOAD_BUDGET_S,
        "the chart",
    )
    return page


def _select(page: ChartPage, timeframe: str, minimum: int) -> PageState:
    page.click(f"timeframe-{timeframe}")
    return page.wait_for(
        lambda s: (
            s.chart_timeframe == timeframe
            and s.pressed_timeframes == (timeframe,)
            and s.candle_count >= minimum
        ),
        STATE_TIMEOUT_S,
        f"the {timeframe} chart with {minimum} candles",
    )


def _markers_are_stored(state: PageState, gateway: StubGateway, run_id: str) -> bool:
    shown = ShownEvents(gateway.stored_events(run_id))
    return list(state.marker_times) == shown.times(state.chart_timeframe) and list(
        state.marker_labels
    ) == shown.labels(state.chart_timeframe)


@pytest.mark.kind("behaviour")
def test_AC_I1_02_chart_with_history_synthetic_label_connected(
    browser: BrowserSession, gateway: StubGateway, set_settings: SetSettings
) -> None:
    """Within 10 s the chart has >= 300 candles, the synthetic label is visible, the status is connected."""
    gateway.generator()
    gateway.feed(set_settings.candle_interval_ms)
    page = browser.new_chart_page()
    page.open()
    page.wait_until(
        lambda s: (
            s.candle_count >= HISTORY_CANDLES
            and s.synthetic_label_visible
            and s.connection_status == "connected"
        ),
        PAGE_LOAD_BUDGET_S,
        "300 candles, visible synthetic label and 'connected'",
    )
    page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I1_03_live_updates_without_reload(
    browser: BrowserSession, gateway: StubGateway, set_settings: SetSettings
) -> None:
    """Over 6 x T the last close changes at least twice inside one candle, 4 candles are added, no reload."""
    gateway.generator()
    gateway.feed(set_settings.candle_interval_ms)
    page = browser.new_chart_page()
    page.open()
    first = page.wait_until(lambda s: s.candle_count >= HISTORY_CANDLES, PAGE_LOAD_BUDGET_S, "300 candles")
    page.mark_as_loaded()
    navigations = page.traffic.main_frame_navigations
    close_changes = 0
    previous = first
    open_times = [first.last_open_time]
    deadline = time.monotonic() + WATCH_INTERVALS * set_settings.candle_interval_s
    last = first
    while time.monotonic() < deadline:
        last = page.snapshot()
        if last.has_chart:
            if last.last_open_time == previous.last_open_time and last.last_close != previous.last_close:
                close_changes += 1
            if last.last_open_time != open_times[-1]:
                open_times.append(last.last_open_time)
            previous = last
        time.sleep(SAMPLE_INTERVAL_S)
    assert close_changes >= MIN_CLOSE_CHANGES, f"last close changed {close_changes} times within one candle"
    assert last.candle_count - first.candle_count >= MIN_NEW_CANDLES, (
        f"{first.candle_count} -> {last.candle_count}"
    )
    # Merge rules: an old or duplicate version never adds a candle and never moves the last candle back.
    assert open_times == sorted(set(open_times)), f"the last candle moved back or repeated: {open_times}"
    new_candles = len(open_times) - 1
    assert last.candle_count - first.candle_count == new_candles, (
        f"{new_candles} new candles but the count grew by {last.candle_count - first.candle_count}"
    )
    assert page.is_same_document() and page.traffic.main_frame_navigations == navigations, (
        "the page was reloaded"
    )
    page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I2_05_every_timeframe_shows_its_history_and_m5_is_live(
    browser: BrowserSession, gateway: StubGateway, set_settings: SetSettings
) -> None:
    """M5, M15, H1, M1 each show >= 300 candles (H1 >= 60) equal to REST; the last M5 candle updates live."""
    interval_s = set_settings.candle_interval_s
    gateway.generator()
    gateway.feed(set_settings.candle_interval_ms)
    page = _open(browser)
    assert page.state().chart_timeframe == "M1", "the page does not open on M1"
    for timeframe in ("M5", "M15", "H1", "M1"):
        minimum = H1_HISTORY_CANDLES if timeframe == "H1" else HISTORY_CANDLES
        first = _select(page, timeframe, minimum)
        watch_s = M1_WATCH_INTERVALS * interval_s if timeframe == "M1" else M1_PER_M5 * interval_s
        closes = {first.last_close}
        deadline = time.monotonic() + watch_s
        last = first
        while time.monotonic() < deadline:
            last = page.state()
            closes.add(last.last_close)
            time.sleep(0.25)
        assert last.candle_count >= minimum, f"{timeframe}: {last.candle_count} candles"
        if timeframe == "M5":
            assert len(closes) >= 2, "the last M5 candle did not update while M1 candles closed"
        ChartSync(page, gateway.candles, timeframe).equals_rest(
            exact=False, timeout_s=EQUAL_TO_REST_TIMEOUT_S
        )
    page.traffic.verify()


def _equals_rest_and_events(page: ChartPage, gateway: StubGateway, run_id: str) -> None:
    ChartSync(page, gateway.candles, "M1").equals_rest(exact=False, timeout_s=EQUAL_TO_REST_TIMEOUT_S)
    ReloadedHistory(page, "M1").has_no_duplicates(HISTORY_CANDLES)
    page.wait_for(
        lambda s: _markers_are_stored(s, gateway, run_id), STATE_TIMEOUT_S, "no M5 marker on the M1 chart"
    )
    MarkerAssertions.select(page, MARKER_TIMEFRAME)
    shown = page.wait_for(
        lambda s: _markers_are_stored(s, gateway, run_id) and len(s.marker_times) > 0,
        STATE_TIMEOUT_S,
        "marker-times equal to the stored events",
    )
    assert len(set(shown.marker_times)) == len(shown.marker_times), f"duplicates: {shown.marker_times}"
    MarkerAssertions.select(page, "M1")


@pytest.mark.kind("behaviour")
def test_AC_I2_10_page_reconnects_without_reload_after_a_restart_and_an_overflow(
    browser: BrowserSession, gateway: StubGateway
) -> None:
    """The gateway closes the socket (going away; buffer overflow): reconnect without reload, same data."""
    gateway.generator()
    gateway.feed(RUN_ROW_INTERVAL_MS)
    run_id = gateway.running_run()
    gateway.wait_events(run_id, 1, EVENT_WAIT_S)
    page = _open(browser)
    page.mark_as_loaded()
    for code, cause in ((GOING_AWAY, "the gateway restart"), (BUFFER_OVERFLOW, "the buffer overflow")):
        assert gateway.close_connections(code) >= 1, f"{cause}: the page had no open connection"
        ConnectionWatch(page).reconnects()
        assert page.is_same_document(), f"the page was reloaded after {cause}"
        _equals_rest_and_events(page, gateway, run_id)
    page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I2_21_sections_freshness_remembered_timeframe_and_time_zone(
    browser: BrowserSession, gateway: StubGateway, set_settings: SetSettings
) -> None:
    """Section errors stay local, freshness turns delayed, the timeframe is remembered, the zone is shown."""
    update_interval_s = set_settings.candle_interval_s / UPDATES_PER_CANDLE
    gateway.generator()
    gateway.feed(RUN_ROW_INTERVAL_MS)
    gateway.running_run()
    # (a) strategy-outcomes down (the gateway answers the events 502): only the markers section fails.
    gateway.upstream(MARKERS_OPERATION, available=False)
    page = browser.new_chart_page()
    page.open()
    state = page.wait_for(
        lambda s: s.candle_count >= HISTORY_CANDLES and s.section_markers == "error",
        MARKERS_ERROR_BUDGET_S,
        "the markers section in error",
    )
    assert state.section_chart == "ok" and state.section_run == "ok", f"other sections affected: {state}"
    moving = page.wait_for(lambda s: s.last_close != state.last_close, STATE_TIMEOUT_S, "candles to move")
    assert moving.connection_status == "connected"
    assert not state.stop_disabled and state.start_disabled, f"run buttons: {state}"
    stop_mark = gateway.mark()
    page.click("run-stop")
    stopped_run = gateway.wait_call(stop_mark, "stopRun").path.split("/")[-2]
    gateway.run_state(stopped_run, "stopped", "user_request")
    page.wait_for(lambda s: s.run_state == "stopped", STATE_TIMEOUT_S, "the run to stop")
    page.wait_for(lambda s: not s.start_disabled, STATE_TIMEOUT_S, "start to be enabled")
    start_mark = gateway.mark()
    page.click("run-start")
    gateway.wait_call(start_mark, "startRun")
    started = page.wait_for(
        lambda s: s.run_state == "starting" and s.run_id not in ("", stopped_run),
        STATE_TIMEOUT_S,
        "the new run",
    )
    gateway.run_state(started.run_id, "running")
    running = page.wait_for(
        lambda s: s.run_state == "running" and s.section_chart == "ok", STATE_TIMEOUT_S, "the run to start"
    )
    assert running.section_run == "ok"
    MarkerAssertions.select(page, MARKER_TIMEFRAME)
    page.mark_as_loaded()
    gateway.upstream(MARKERS_OPERATION, available=True)
    page.wait_for(lambda s: s.section_markers == "ok", MARKERS_RECOVERY_S, "the markers section to recover")
    stored = ShownEvents(gateway.wait_events(running.run_id, 1, EVENT_WAIT_S)).times(MARKER_TIMEFRAME)
    page.wait_for(
        lambda s: _markers_are_stored(s, gateway, running.run_id) and len(s.marker_times) > 0,
        EVENT_WAIT_S,
        f"markers to appear without a reload (first stored: {stored[:1]})",
    )
    assert page.is_same_document(), "the page was reloaded"
    MarkerAssertions.select(page, "M1")
    page.traffic.verify()
    # (b) candle publication paused while the WebSocket stays open.
    page.wait_for(lambda s: s.freshness == "fresh", STATE_TIMEOUT_S, "fresh data")
    gateway.pause()
    delayed = page.wait_for(
        lambda s: s.freshness == "delayed", DELAYED_AFTER_UPDATES * update_interval_s, "delayed data"
    )
    assert delayed.connection_status == "connected", delayed
    gateway.feed(set_settings.candle_interval_ms)
    page.wait_for(lambda s: s.freshness == "fresh", FRESH_AFTER_RESTART_S, "fresh data after the restart")
    # (c) the timeframe survives a reload.
    MarkerAssertions.select(page, "M15")
    page.reload()
    page.wait_for(
        lambda s: s.chart_timeframe == "M15" and s.pressed_timeframes == ("M15",),
        PAGE_LOAD_BUDGET_S,
        "the chart on M15",
    )
    page.traffic.verify()
    page.close()
    # (d) the browser's time zone.
    zoned = browser.new_chart_page(timezone_id="Europe/Kyiv")
    zoned.open()
    shown = zoned.wait_for(
        lambda s: s.time_zone != "" and s.candle_count >= HISTORY_CANDLES, PAGE_LOAD_BUDGET_S, "the zone"
    )
    assert shown.time_zone in KYIV_NAMES, shown.time_zone
    zoned.traffic.verify()
