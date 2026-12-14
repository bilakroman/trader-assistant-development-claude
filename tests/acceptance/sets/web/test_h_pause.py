"""The pause of the replay on the page: AC-I9-14, AC-I9-15 and NC-I9-02.

Written from acceptance-i9.md and ws-protocol.md ("Replay pause"). The stub gateway plays the replay of the
EURUSD fixture and the oracle's every-fifth-candle events; its pause and resume answer by the contract, hold
and continue the feed and are recorded. The page reads `replay-pause` (the control, "Pause" or "Resume") and
`replay-paused` (the text of the paused state). The stub publishes one M1 row every 100 ms here, so an M5
chart gets a candle twice a second and an event every 2.5 s.
"""

from __future__ import annotations

import time

import pytest

from acceptance.browser import BrowserSession, ChartPage, PageState
from acceptance.markers import MarkerAssertions
from acceptance.pagesync import ChartSync
from acceptance.webset import ShownEvents, StubGateway

PAGE_LOAD_BUDGET_S = 15.0
STATE_TIMEOUT_S = 15.0
ADVANCE_TIMEOUT_S = 30.0
# ws-protocol.md: a change made elsewhere is picked up by the read of the source every 10 s.
OTHER_PAGE_BUDGET_S = 15.0
SOURCE_POLL_S = 10.0
FIXTURE_ROWS = 2447
ROW_INTERVAL_MS = 100
FINISHING_ROWS = 150
SETTLE_S = 1.0
# Longer than the page's freshness threshold (1.5 s) and than the time between two events.
STAND_WATCH_S = 6.0
SAMPLE_S = 0.25
CHART = "M5"
PAUSE_LABEL, RESUME_LABEL = "Pause", "Resume"
PAUSE_OPERATION, RESUME_OPERATION = "pauseSource", "resumeSource"
SOURCE_OPERATION = "getMarketSource"
PAUSE_ID, START_ID, STOP_ID = "replay-pause", "run-start", "run-stop"


def _open(browser: BrowserSession) -> ChartPage:
    page = browser.new_chart_page()
    page.open()
    page.wait_for(
        lambda s: s.candle_count > 0 and s.connection_status == "connected", PAGE_LOAD_BUDGET_S, "the chart"
    )
    MarkerAssertions.select(page, CHART)
    return page


def _is_paused(state: PageState) -> bool:
    return state.replay_paused and state.replay_control == RESUME_LABEL


def _is_playing(state: PageState) -> bool:
    return not state.replay_paused and state.replay_control == PAUSE_LABEL


def _picture(state: PageState) -> tuple[object, ...]:
    """What stands still while the replay is paused."""
    return (
        state.candle_count,
        state.last_open_time,
        state.last_close,
        state.marker_times,
        state.replay_cursor_time,
    )


def _stands(page: ChartPage, seconds: float, what: str) -> PageState:
    """The chart and the markers do not change for `seconds`; the page says paused and not `delayed`."""
    first = page.state()
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        time.sleep(SAMPLE_S)
        state = page.state()
        assert _picture(state) == _picture(first), f"{what}: the page moved: {first} -> {state}"
        assert _is_paused(state), f"{what}: not shown as paused: {state}"
        assert state.freshness != "delayed", f"{what}: the paused replay is shown as delayed"
    return first


def _switch(page: ChartPage, gateway: StubGateway, operation: str) -> None:
    """Press the control: one request of `operation`, answered 200, and the control follows."""
    mark = gateway.mark()
    page.click(PAUSE_ID)
    wanted = _is_paused if operation == PAUSE_OPERATION else _is_playing
    page.wait_for(wanted, STATE_TIMEOUT_S, f"the control after {operation}")
    calls = gateway.calls_since(mark).operation(operation)
    assert [call.status for call in calls] == [200], f"{operation}: {calls}"


def _playing_replay(gateway: StubGateway, rows_to_play: int | None = None) -> None:
    """A replay with rows still to come, not yet fed."""
    history = FIXTURE_ROWS // 2 if rows_to_play is None else FIXTURE_ROWS - rows_to_play
    gateway.replay(history_rows=history)


@pytest.mark.kind("behaviour")
def test_AC_I9_14_pause_reload_a_second_page_and_resume(
    browser: BrowserSession, gateway: StubGateway
) -> None:
    """The control follows the state; chart and markers stand and go on; reload and second page agree."""
    _playing_replay(gateway)
    run_id = gateway.running_run()
    gateway.feed(ROW_INTERVAL_MS)
    page, other = _open(browser), _open(browser)
    for each in (page, other):
        each.wait_for(_is_playing, STATE_TIMEOUT_S, "the control of a playing replay")
    page.wait_for(
        lambda s: s.run_id == run_id and len(s.marker_times) > 0, ADVANCE_TIMEOUT_S, "a marker of the run"
    )
    _switch(page, gateway, PAUSE_OPERATION)
    assert gateway.source()["state"] == "paused"
    assert page.state().replay_paused_text, "the paused state has no text"
    other.wait_for(_is_paused, OTHER_PAGE_BUDGET_S, "the second page to show the pause")
    time.sleep(SETTLE_S)
    frozen = _stands(page, STAND_WATCH_S, "after the pause")
    ChartSync(page, gateway.candles, CHART).equals_rest(exact=True)
    page.reload()
    reloaded = page.wait_for(
        lambda s: _is_paused(s) and _picture(s)[1:4] == _picture(frozen)[1:4],
        PAGE_LOAD_BUDGET_S,
        "the same picture after a reload",
    )
    assert reloaded.freshness != "delayed", "delayed after a reload of a paused replay"
    _stands(page, SOURCE_POLL_S / 2, "after the reload")
    _switch(page, gateway, RESUME_OPERATION)
    page.wait_for(
        lambda s: s.last_open_time > frozen.last_open_time and s.marker_times[-1:] > frozen.marker_times[-1:],
        ADVANCE_TIMEOUT_S,
        "candles and markers to go on after the resume",
    )
    other.wait_for(
        lambda s: _is_playing(s) and s.last_open_time > frozen.last_open_time,
        OTHER_PAGE_BUDGET_S,
        "the second page to show the resume",
    )
    ChartSync(page, gateway.candles, CHART).equals_rest(exact=False)
    page.traffic.verify()
    other.traffic.verify()


def _start(page: ChartPage, gateway: StubGateway, previous: str) -> str:
    """Press "Start" and let the executor confirm the new run."""
    page.wait_for(lambda s: not s.start_disabled, STATE_TIMEOUT_S, "start enabled")
    mark = gateway.mark()
    page.click(START_ID)
    gateway.wait_call(mark, "startRun")
    started = page.wait_for(
        lambda s: s.run_id not in ("", previous) and s.run_state == "starting",
        STATE_TIMEOUT_S,
        "a new run",
    )
    gateway.run_state(started.run_id, "running")
    page.wait_for(
        lambda s: s.run_state == "running" and s.run_id == started.run_id, STATE_TIMEOUT_S, "running"
    )
    return started.run_id


@pytest.mark.kind("behaviour")
def test_AC_I9_15_the_pause_does_not_depend_on_runs(browser: BrowserSession, gateway: StubGateway) -> None:
    """Pause without a run; start and stop while paused keep it; the new run gets candles after resume."""
    _playing_replay(gateway)
    gateway.feed(ROW_INTERVAL_MS)
    page = _open(browser)
    before = page.wait_for(_is_playing, STATE_TIMEOUT_S, "the control without a run")
    assert before.run_id == "" and not before.replay_control_disabled, before
    _switch(page, gateway, PAUSE_OPERATION)
    switched = gateway.mark()
    time.sleep(SETTLE_S)
    standing = page.state()
    first = _start(page, gateway, "")
    page.click(STOP_ID)
    gateway.wait_call(switched, "stopRun")
    gateway.run_state(first, "stopped", "user_request")
    stopped = page.wait_for(lambda s: s.run_state == "stopped", STATE_TIMEOUT_S, "the run to stop")
    assert _is_paused(stopped), f"Stop lifted the pause: {stopped}"
    assert gateway.source()["state"] == "paused", "Stop lifted the pause of the source"
    second = _start(page, gateway, first)
    deadline = time.monotonic() + STAND_WATCH_S
    while time.monotonic() < deadline:
        time.sleep(SAMPLE_S)
        state = page.state()
        assert (state.run_id, state.run_state, state.run_reason) == (second, "running", ""), state
        assert _is_paused(state) and state.freshness != "delayed", state
        assert _picture(state) == _picture(standing), f"candles while paused: {standing} -> {state}"
    lifted = gateway.calls_since(switched).operation(RESUME_OPERATION)
    assert not lifted, f"a start or stop resumed the replay: {lifted}"
    _switch(page, gateway, RESUME_OPERATION)
    page.wait_for(
        lambda s: s.last_open_time > standing.last_open_time and len(s.marker_times) > 0,
        ADVANCE_TIMEOUT_S,
        "candles and markers of the new run after the resume",
    )
    page.wait_for(
        lambda s: s.marker_times == tuple(ShownEvents(gateway.stored_events(second)).times(CHART)),
        ADVANCE_TIMEOUT_S,
        "the markers to be the new run's events",
    )
    page.traffic.verify()


def _source_read(page: ChartPage, gateway: StubGateway, mark: int) -> PageState:
    """The page has read the source and had time to apply it."""
    gateway.wait_call(mark, SOURCE_OPERATION, PAGE_LOAD_BUDGET_S)
    time.sleep(SETTLE_S)
    return page.state()


def _cannot_pause(state: PageState) -> bool:
    return (state.replay_control == "" or state.replay_control_disabled) and not state.replay_paused


@pytest.mark.kind("behaviour")
def test_NC_I9_02_no_control_in_generator_mode(browser: BrowserSession, gateway: StubGateway) -> None:
    """In generator mode the page has no pause control and no paused text."""
    gateway.generator()
    mark = gateway.mark()
    page = _open(browser)
    state = _source_read(page, gateway, mark)
    assert state.data_source == "synthetic", state
    assert state.replay_control == "" and not state.replay_paused, f"a control in generator mode: {state}"
    page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_NC_I9_02_the_control_cannot_be_used_after_the_end(
    browser: BrowserSession, gateway: StubGateway
) -> None:
    """A page opened after `finished`, and a page that sees the replay finish: no usable control."""
    gateway.replay()
    mark = gateway.mark()
    page = _open(browser)
    page.wait_for(lambda s: s.replay_finished, PAGE_LOAD_BUDGET_S, "replay-finished")
    assert _cannot_pause(_source_read(page, gateway, mark)), page.state()
    page.close()
    _playing_replay(gateway, rows_to_play=FINISHING_ROWS)
    page = _open(browser)
    page.wait_for(_is_playing, STATE_TIMEOUT_S, "the control before the end")
    mark = gateway.mark()
    gateway.feed(ROW_INTERVAL_MS)
    page.wait_for(
        lambda s: s.replay_finished and _cannot_pause(s), ADVANCE_TIMEOUT_S + SOURCE_POLL_S, "no control"
    )
    pressed = gateway.calls_since(mark).operation(PAUSE_OPERATION)
    assert not pressed, f"the page paused by itself: {pressed}"
    page.traffic.verify()
