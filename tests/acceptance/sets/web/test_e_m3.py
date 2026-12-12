"""Checks of the web set for the timeframe M3 of iteration 4: AC-I4-12.

Written from acceptance-i4.md (AC-I4-12, stable selector `timeframe-M3`), design-i4.md ("M3 timeframe", web:
the switcher shows M1, M3, M5, M15, H1 in this order, the remembered timeframe accepts M3) and ws-protocol.md
(placement, D-046: the marker sits on the chart candle whose interval contains `event_time`; an M5 event at
10:05 is drawn on the M3 candle of 10:03). The stub gateway serves the replay of the EURUSD fixture with the
oracle's candles of every timeframe (M3 included) and the stored events of a finished run of
demo-h1-direction. The events of the demo strategies name M5 and are drawn only on M5 (contract set 1.5.0,
visibility), so copies of them that name no timeframe stand on every chart. Every event of demo-h1-direction
falls on a full hour, which is also the start of an M3 candle; the not nested case of the placement rule
(10:05 on 10:03) is therefore shown with a copy of a demo-buy event at a minute inside an M3 candle, on a new
page, which opens on the remembered M3.
"""

from __future__ import annotations

import time

import pytest

from acceptance.browser import BrowserSession, ChartPage, PageState
from acceptance.jsontypes import JsonObject
from acceptance.markers import ExpectedMarkers, MarkerAssertions
from acceptance.oracle import DEMO_BUY, M3, parse_utc
from acceptance.pagesync import ChartSync
from acceptance.webset import ShownMarkers, StubGateway

PAGE_LOAD_BUDGET_S = 15.0
SWITCH_SETTLE_S = 1.0
DEFAULT_PAGE_LIMIT = 300
CANDLES_PATH = "/api/v1/candles"
ROUTE_STRATEGY = "demo-h1-direction"
BUTTON_ORDER = ("M1", "M3", "M5", "M15", "H1")
ROUTE = ("M1", "M3", "M5", "M15", "H1", "M3")  # the page opens on M1; five switches follow
M3_MINUTES = 3
INSIDE_M3 = 2  # minute % 3 of a time inside an M3 candle, such as 10:05 in the candle of 10:03
COPY_TYPES = 4
COPY_WINDOW = slice(-200, -60)  # M1 candles that every chart timeframe holds


def _open(browser: BrowserSession) -> ChartPage:
    page = browser.new_chart_page()
    page.open()
    page.wait_for(
        lambda s: s.candle_count > 0 and s.connection_status == "connected", PAGE_LOAD_BUDGET_S, "the chart"
    )
    return page


class M3Placement:
    """The non-nested placement of an M5 event on M3 (ws-protocol.md, D-046)."""

    @staticmethod
    def assert_not_nested_case(state: PageState, events: list[JsonObject]) -> None:
        """At least one drawn event lies inside an M3 candle (not at its start) and sits on that candle."""
        drawn = dict(zip(state.marker_times, state.marker_candle_times, strict=False))
        inside = [
            str(event["event_time"])
            for event in events
            if parse_utc(str(event["event_time"])).minute % M3_MINUTES and str(event["event_time"]) in drawn
        ]
        assert inside, "no event drawn on M3 lies inside an M3 candle: the not nested case is not shown"
        for event_time in inside:
            assert drawn[event_time] == ExpectedMarkers.containing(event_time, M3), (
                f"the event at {event_time} is drawn on {drawn[event_time]}, "
                f"the M3 candle containing it is {ExpectedMarkers.containing(event_time, M3)}"
            )


def _with_unscoped_copies(gateway: StubGateway, run_id: str) -> list[JsonObject]:
    """The run's events and copies that name no timeframe, each at a time inside an M3 candle."""
    m1 = [str(c["open_time"]) for c in gateway.candles.history("M1")[COPY_WINDOW]]
    inside = [moment for moment in m1 if parse_utc(moment).minute % M3_MINUTES == INSIDE_M3]
    return gateway.add_unscoped_copies(run_id, inside[::5][:COPY_TYPES])


def _assert_chart_equals_stub(page: ChartPage, gateway: StubGateway, timeframe: str, limit: int) -> None:
    history = gateway.candles.history(timeframe)
    shown = ChartSync(page, gateway.candles, timeframe).equals_rest(exact=True)
    assert shown.candle_count == min(len(history), limit), (
        f"{timeframe}: {shown.candle_count} candles on the chart, "
        f"the stub holds {len(history)} (limit {limit})"
    )
    received = page.traffic.last_items(CANDLES_PATH)
    assert received == history[-len(received) :], (
        f"{timeframe}: the page received other candles than the stub's"
    )
    assert {str(item["timeframe"]) for item in received} == {timeframe}, f"{timeframe}: {received[:1]}"


@pytest.mark.kind("behaviour")
def test_AC_I4_12_m3_on_the_page(browser: BrowserSession, gateway: StubGateway) -> None:
    """M1 -> M3 -> M5 -> M15 -> H1 -> M3, reload: the button between M1 and M5, one candle request per
    switch, no events request, the chart equals the stub's candles, markers by the placement rule; M3 kept."""
    gateway.replay()
    run_id = gateway.finished_run(ROUTE_STRATEGY)
    assert gateway.stored_events(run_id), f"{ROUTE_STRATEGY}: no stored event"
    events = _with_unscoped_copies(gateway, run_id)
    mark = gateway.mark()
    page = _open(browser)
    buttons = page.state().timeframe_buttons
    assert buttons == BUTTON_ORDER, f"timeframe buttons {buttons}, expected {BUTTON_ORDER}"
    for index, timeframe in enumerate(ROUTE):
        if index:
            mark = gateway.mark()
            MarkerAssertions.select(page, timeframe)
        gateway.wait_call(mark, "listCandles")
        time.sleep(SWITCH_SETTLE_S)
        calls = gateway.calls_since(mark)
        requests = calls.candles(timeframe)
        assert len(requests) == 1 and len(calls.candles()) == 1, (
            f"{timeframe}: candle requests: {calls.describe()}"
        )
        if index:
            assert not calls.operation("listRunEvents"), (
                f"{timeframe}: events were requested: {calls.describe()}"
            )
        limit = int(requests[0].query_value("limit") or DEFAULT_PAGE_LIMIT)
        _assert_chart_equals_stub(page, gateway, timeframe, limit)
        times = [str(c["open_time"]) for c in gateway.candles.history(timeframe)]
        assert ShownMarkers.equal(page, timeframe, events, times).marker_times, f"{timeframe}: no marker"
    page.reload()
    remembered = page.wait_for(
        lambda s: s.candle_count > 0 and s.chart_timeframe != "", PAGE_LOAD_BUDGET_S, "the reloaded chart"
    )
    assert remembered.chart_timeframe == M3 and remembered.pressed_timeframes == (M3,), (
        f"M3 is not remembered after a reload: {remembered.chart_timeframe} {remembered.pressed_timeframes}"
    )
    page.traffic.verify()
    page.close()
    gateway.replay()
    buys = _with_unscoped_copies(gateway, gateway.finished_run(DEMO_BUY))
    page = _open(browser)
    # A new page opens in a fresh browser context with empty local storage, so it starts on the default
    # timeframe; remembering M3 is checked by the reload above (CR-T-I4-10-2).
    MarkerAssertions.select(page, M3)
    times = [str(c["open_time"]) for c in gateway.candles.history(M3)]
    state = ShownMarkers.equal(page, M3, buys, times)
    M3Placement.assert_not_nested_case(state, buys)
    page.traffic.verify()
