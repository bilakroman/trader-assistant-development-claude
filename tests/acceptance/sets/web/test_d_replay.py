"""The page in replay mode: the page parts of AC-I3-08, AC-I3-09, AC-I3-11, AC-I3-13 and NC-I3-02.

The stub gateway plays the replay of the EURUSD fixture (`histdata`, source state with cursor and `finished`)
and the oracle's events of the demo strategies; web reads the source with every full load and every 10 s.
"""

from __future__ import annotations

import time

import pytest

from acceptance.browser import BrowserSession, ChartPage, PageState
from acceptance.jsontypes import JsonObject
from acceptance.markers import MarkerAssertions
from acceptance.oracle import STRATEGY_IDS
from acceptance.pagesync import ChartSync, EndOfDataWatch
from acceptance.polling import Poller
from acceptance.webset import ShownMarkers, StubGateway

PAGE_LOAD_BUDGET_S = 15.0
STATE_TIMEOUT_S = 60.0
FRESH_WATCH_S = 10.0
FINISH_TIMEOUT_S = 300.0
INSTRUMENT = "EURUSD"
FIXTURE_ROWS = 2447
WATCHED_ROWS = 400
WATCH_ROW_INTERVAL_MS = 50
REWIND_ROW_INTERVAL_MS = 20
DEFAULT_PAGE_LIMIT = 300
SWITCH_SETTLE_S = 1.0
TIMEFRAMES = ("M1", "M5", "M15", "H1")
TIMEFRAME_ROUTE = ("M1", "M5", "M15", "H1", "M1")  # the page opens on M1; four switches follow
EVENT_TYPES = {"MARKER", "BUY", "SELL", "MESSAGE"}
ROUTE_STRATEGY = "demo-h1-direction"
MARKER_TIMEFRAME = "M5"  # the timeframe of the demo strategies' events: no other chart shows them
COPY_FIRST_BACK = 100  # M1 candles before the end of the data, where the copies without a timeframe stand
COPY_SPACING = 7


def _open(browser: BrowserSession, timeframe: str = "M1") -> ChartPage:
    page = browser.new_chart_page()
    page.open()
    page.wait_for(
        lambda s: s.candle_count > 0 and s.connection_status == "connected", PAGE_LOAD_BUDGET_S, "the chart"
    )
    if timeframe != "M1":
        MarkerAssertions.select(page, timeframe)
    return page


def _assert_source_label(state: PageState, instrument: str) -> None:
    assert state.data_source == "histdata", f"data-source is {state.data_source!r}"
    assert state.data_instrument == instrument, f"data-instrument is {state.data_instrument!r}"
    assert "Historical data (histdata)" in state.source_label and instrument in state.source_label, (
        state.source_label
    )


def _with_unscoped_copies(gateway: StubGateway, run_id: str) -> list[JsonObject]:
    """The run's events and copies that name no timeframe, so that every chart timeframe shows markers."""
    m1 = [str(c["open_time"]) for c in gateway.candles.history("M1")]
    times = [m1[-COPY_FIRST_BACK + index * COPY_SPACING] for index in range(len(EVENT_TYPES))]
    return gateway.add_unscoped_copies(run_id, times)


@pytest.mark.kind("behaviour")
def test_AC_I3_08_end_of_data_on_m5_and_h1(browser: BrowserSession, gateway: StubGateway) -> None:
    """Pages on M5 and H1 stay open to the end: the cursor moves, `finished` shows, freshness stays fresh."""
    for timeframe in ("M5", "H1"):
        gateway.replay(history_rows=FIXTURE_ROWS - WATCHED_ROWS)
        page = _open(browser, timeframe)
        gateway.feed(WATCH_ROW_INTERVAL_MS)
        first = page.wait_for(
            lambda s: bool(s.replay_cursor_time), PAGE_LOAD_BUDGET_S, f"{timeframe}: replay-cursor"
        )
        moved = page.wait_for(
            lambda s, before=first.replay_cursor_time: (  # type: ignore[misc]
                bool(s.replay_cursor_time) and s.replay_cursor_time > before
            ),
            PAGE_LOAD_BUDGET_S,
            f"{timeframe}: replay-cursor to advance",
        )
        assert moved.replay_cursor_time > first.replay_cursor_time
        Poller(0.5).until(
            lambda: True if gateway.source()["state"] == "finished" else None,
            FINISH_TIMEOUT_S,
            "the replay to finish",
        )
        EndOfDataWatch({timeframe: page}, FRESH_WATCH_S, STATE_TIMEOUT_S).watch(time.monotonic())
        ChartSync(page, gateway.candles, timeframe).equals_rest(exact=True)
        page.traffic.verify()
        page.close()


@pytest.mark.kind("behaviour")
def test_AC_I3_09_rewind_full_load_by_itself_and_run_failed(
    browser: BrowserSession, gateway: StubGateway
) -> None:
    """Replay restarted half way: the page loads anew by itself, shows `failed` `data_rewound`, = REST."""
    gateway.replay(history_rows=FIXTURE_ROWS // 2)
    run_id = gateway.running_run()
    gateway.feed(WATCH_ROW_INTERVAL_MS)
    page = _open(browser, MARKER_TIMEFRAME)
    gateway.wait_events(run_id, 1, STATE_TIMEOUT_S)
    page.wait_for(
        lambda s: s.run_state == "running" and len(s.marker_times) >= 1, STATE_TIMEOUT_S, "a marker"
    )
    MarkerAssertions.select(page, "M1")
    navigations = page.traffic.main_frame_navigations
    last_before = page.state().last_open_time
    stored_before = gateway.stored_events(run_id)
    gateway.rewind()
    gateway.feed(REWIND_ROW_INTERVAL_MS)
    gateway.run_state(run_id, "failed", "data_rewound")
    page.wait_for(
        lambda s: s.run_state == "failed" and "data_rewound" in s.run_reason,
        STATE_TIMEOUT_S,
        "run-state failed",
    )
    page.wait_for(
        lambda s: bool(s.last_open_time) and s.last_open_time < last_before,
        STATE_TIMEOUT_S,
        "the page to load the rewound candles",
    )
    assert page.traffic.main_frame_navigations == navigations, (
        "the page was reloaded instead of loading by itself"
    )
    ChartSync(page, gateway.candles, "M1").equals_rest(exact=False)
    assert gateway.stored_events(run_id)[: len(stored_before)] == stored_before, (
        "the failed run's events changed"
    )
    page.wait_for(lambda s: not s.start_disabled, STATE_TIMEOUT_S, "start enabled")
    mark = gateway.mark()
    page.click("run-start")
    gateway.wait_call(mark, "startRun")
    started = page.wait_for(
        lambda s: s.run_id not in ("", run_id) and s.run_state == "starting", STATE_TIMEOUT_S, "a new run"
    )
    gateway.run_state(started.run_id, "running")
    page.wait_for(
        lambda s: s.run_state == "running" and s.run_id == started.run_id, STATE_TIMEOUT_S, "running"
    )
    Poller(0.5).until(
        lambda: True if gateway.source()["state"] == "finished" else None,
        FINISH_TIMEOUT_S,
        "the replay to finish",
    )
    ChartSync(page, gateway.candles, "M1").equals_rest(exact=True)
    assert page.traffic.main_frame_navigations == navigations, "the page was reloaded"
    page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I3_11_markers_of_each_demo_strategy_on_every_timeframe(
    browser: BrowserSession, gateway: StubGateway
) -> None:
    """For each demo strategy: marker-times, -types, -sides and -labels equal, on M1, M5, M15 and H1, the
    stored events that the timeframe shows (the strategies' own events name M5, the copies none)."""
    seen: set[str] = set()
    histories: dict[str, list[str]] = {}
    for strategy in STRATEGY_IDS:
        gateway.replay()
        run_id = gateway.finished_run(strategy)
        assert gateway.stored_events(run_id), f"{strategy}: no stored event"
        events = _with_unscoped_copies(gateway, run_id)
        if not histories:
            histories = {
                timeframe: [str(c["open_time"]) for c in gateway.candles.history(timeframe)]
                for timeframe in TIMEFRAMES
            }
        page = _open(browser)
        page.wait_for(lambda s, wanted=run_id: s.run_id == wanted, PAGE_LOAD_BUDGET_S, f"{strategy}: the run")  # type: ignore[misc]
        for timeframe in TIMEFRAMES:
            if timeframe != "M1":
                MarkerAssertions.select(page, timeframe)
            state = ShownMarkers.equal(page, timeframe, events, histories[timeframe])
            assert state.marker_times, f"{strategy} {timeframe}: no marker"
            seen |= set(state.marker_types)
        page.traffic.verify()
        page.close()
    assert seen >= EVENT_TYPES, f"event types never drawn: {sorted(EVENT_TYPES - seen)}"


@pytest.mark.kind("behaviour")
def test_AC_I3_13_every_timeframe_in_replay_mode(browser: BrowserSession, gateway: StubGateway) -> None:
    """M1 -> M5 -> M15 -> H1 -> M1: REST candles, source label, no gap filled, markers, one request each."""
    gateway.replay()
    run_id = gateway.finished_run(ROUTE_STRATEGY)
    events = _with_unscoped_copies(gateway, run_id)
    mark = gateway.mark()
    page = _open(browser)
    state = page.wait_for(lambda s: bool(s.data_source), PAGE_LOAD_BUDGET_S, "source-label")
    _assert_source_label(state, INSTRUMENT)
    for index, timeframe in enumerate(TIMEFRAME_ROUTE):
        if index:
            mark = gateway.mark()
            MarkerAssertions.select(page, timeframe)
        gateway.wait_call(mark, "listCandles")
        time.sleep(SWITCH_SETTLE_S)
        calls = gateway.calls_since(mark)
        candle_requests = calls.candles(timeframe)
        assert len(candle_requests) == 1 and len(calls.candles()) == 1, (
            f"{timeframe}: candle requests: {calls.describe()}"
        )
        if index:
            assert not calls.operation("listRunEvents"), (
                f"{timeframe}: events were requested: {calls.describe()}"
            )
        history = gateway.candles.history(timeframe)
        shown = ChartSync(page, gateway.candles, timeframe).equals_rest(exact=True)
        limit = int(candle_requests[0].query_value("limit") or DEFAULT_PAGE_LIMIT)
        assert shown.candle_count == min(len(history), limit), (
            f"{timeframe}: {shown.candle_count} candles on the chart, REST holds {len(history)} "
            f"(page limit {limit}): a gap was filled"
        )
        times = [str(c["open_time"]) for c in history]
        assert ShownMarkers.equal(page, timeframe, events, times).marker_times, f"{timeframe}: no marker"
        _assert_source_label(shown, INSTRUMENT)
        assert not shown.synthetic_label_visible, "synthetic-label is visible on replayed data"
    MarkerAssertions.select(page, "H1")
    page.reload()
    remembered = page.wait_for(
        lambda s: s.candle_count > 0 and s.chart_timeframe != "", PAGE_LOAD_BUDGET_S, "the reloaded chart"
    )
    assert remembered.chart_timeframe == "H1" and remembered.pressed_timeframes == ("H1",), (
        f"H1 is not remembered after a reload: {remembered.chart_timeframe}"
    )
    page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_NC_I3_02_replay_finished_without_data(browser: BrowserSession, gateway: StubGateway) -> None:
    """The source is `finished` without a cursor (start after the data): the page shows `replay-finished`."""
    source = gateway.replay(history_rows=0, published=False)
    assert source["state"] == "finished" and "cursor_time" not in source, source
    page = browser.new_chart_page()
    page.open()
    page.wait_for(lambda s: s.replay_finished, PAGE_LOAD_BUDGET_S, "replay-finished")
    page.traffic.verify()
