"""Marker actions on the page (contract set 1.4.0): AC-I7-13 and NC-I7-01.

The stub gateway stores the events the check builds (`run-custom-events`) and sends them as `strategy_event`
frames; a `strategy_events` subscription matches the instrument only, so events of any
`details.timeframe` reach the page. The traffic observer of the page validates every frame it receives.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from acceptance.browser import BrowserSession, ChartPage, PageState
from acceptance.jsontypes import JsonObject
from acceptance.markers import ExpectedMarkers
from acceptance.oracle import MINUTES, format_utc, parse_utc
from acceptance.oracleevents import OracleRunEvents
from acceptance.webset import INSTRUMENT, StubGateway

PAGE_LOAD_BUDGET_S = 10.0
HISTORY_CANDLES = 300
STATE_TIMEOUT_S = 10.0
QUIET_S = 2.0
STRATEGY = "market-structure"
LABEL_FORMAT = "{text} ({timeframe})"
CREATE, UPDATE, HIDE = "create", "update", "hide"


class RunEvents:
    """The events of one run, built in the order of their sequence; times step back from a base candle."""

    def __init__(self, run_id: str, chart_timeframe: str, last_open_time: str) -> None:
        """Event times are the open_time values of the chart's last candles (one candle apart)."""
        self._run_id = run_id
        self._step = timedelta(minutes=MINUTES[chart_timeframe])
        self._last = parse_utc(last_open_time)
        self._sequence = 0

    def candle_time(self, candles_back: int) -> str:
        """open_time of the chart candle candles_back before the last one."""
        return format_utc(self._last - candles_back * self._step)

    def marker(self, candles_back: int, text: str, timeframe: str, marker_id: str, action: str) -> JsonObject:
        """The next event: a MARKER with a marker action."""
        return self._event(
            candles_back,
            "MARKER",
            text,
            {"timeframe": timeframe, "marker_id": marker_id, "marker_action": action},
        )

    def plain(self, candles_back: int, text: str, timeframe: str) -> JsonObject:
        """The next event: a BUY without a marker action."""
        return self._event(candles_back, "BUY", text, {"timeframe": timeframe, "price": "1.10000"})

    def _event(self, candles_back: int, kind: str, text: str, details: JsonObject) -> JsonObject:
        self._sequence += 1
        return {
            "event_id": OracleRunEvents.event_id(self._run_id, self._sequence),
            "run_id": self._run_id,
            "strategy_id": STRATEGY,
            "sequence": self._sequence,
            "event_time": self.candle_time(candles_back),
            "type": kind,
            "content": {"text": text},
            "details": {"instrument": INSTRUMENT, **details},
        }


class Picture:
    """What the chart shows about its markers, in marker order."""

    def __init__(self, state: PageState) -> None:
        """Take the marker lists of state."""
        self.candles = state.marker_candle_times
        self.texts = state.marker_texts
        self.timeframes = state.marker_timeframes
        self.labels = state.marker_labels

    def __eq__(self, other: object) -> bool:
        """Two pictures are equal when every list is."""
        return isinstance(other, Picture) and vars(self) == vars(other)

    def __repr__(self) -> str:
        """The lists, for a failure message."""
        return f"Picture({vars(self)})"


def _open(browser: BrowserSession, gateway: StubGateway) -> tuple[ChartPage, str, RunEvents]:
    gateway.generator()
    run_id = gateway.running_run()
    page = browser.new_chart_page()
    page.open()
    state = page.wait_for(
        lambda s: (
            s.candle_count >= HISTORY_CANDLES and s.connection_status == "connected" and s.run_id == run_id
        ),
        PAGE_LOAD_BUDGET_S,
        "the chart with the run",
    )
    return page, run_id, RunEvents(run_id, state.chart_timeframe, state.last_open_time)


def _markers_shown(page: ChartPage, candles: list[str], description: str) -> PageState:
    return page.wait_for(lambda s: list(s.marker_candle_times) == candles, STATE_TIMEOUT_S, description)


def _picture_after_reload(page: ChartPage, run_id: str, candles: list[str]) -> PageState:
    page.reload()
    page.wait_for(
        lambda s: s.candle_count >= HISTORY_CANDLES and s.run_id == run_id,
        PAGE_LOAD_BUDGET_S,
        "the reloaded chart",
    )
    return _markers_shown(page, candles, "the markers after the reload")


@pytest.mark.kind("behaviour")
def test_AC_I7_13_marker_actions_and_timeframes_are_shown_live_and_after_a_reload(
    browser: BrowserSession, gateway: StubGateway
) -> None:
    """create A, create B, update A, hide B, a plain event: A updated in place, B gone, timeframes shown."""
    page, run_id, run = _open(browser, gateway)
    chart_timeframe = page.state().chart_timeframe
    events = [
        run.marker(5, "A first", "M15", "level-a", CREATE),
        run.marker(4, "B", "H1", "level-b", CREATE),
        run.marker(3, "A second", "M3", "level-a", UPDATE),
        run.marker(2, "B", "H1", "level-b", HIDE),
        run.plain(1, "signal", "M5"),
    ]
    gateway.custom_events(run_id, events, publish=True)
    candles = [
        ExpectedMarkers.containing(run.candle_time(5), chart_timeframe),
        ExpectedMarkers.containing(run.candle_time(1), chart_timeframe),
    ]
    live = _markers_shown(page, candles, "A on its create candle and the event without action")
    assert live.marker_texts[0] == "A second", f"A keeps the text of its update: {live.marker_texts}"
    assert live.marker_texts[1] == "signal", live.marker_texts
    assert live.marker_timeframes == ("M3", "M5"), f"timeframes of the drawn events: {live.marker_timeframes}"
    wanted_labels = (
        LABEL_FORMAT.format(text="A second", timeframe="M3"),
        LABEL_FORMAT.format(text="signal", timeframe="M5"),
    )
    assert live.marker_labels == wanted_labels, f"labels: {live.marker_labels}"
    reloaded = _picture_after_reload(page, run_id, candles)
    assert Picture(reloaded) == Picture(live), f"live {Picture(live)} != reloaded {Picture(reloaded)}"
    page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_NC_I7_01_actions_on_an_unknown_or_hidden_marker_change_nothing(
    browser: BrowserSession, gateway: StubGateway
) -> None:
    """update and hide without create, update after hide: the chart is unchanged, the events stay stored."""
    page, run_id, run = _open(browser, gateway)
    chart_timeframe = page.state().chart_timeframe
    created = [run.marker(6, "A", "M5", "level-a", CREATE)]
    gateway.custom_events(run_id, created, publish=True)
    candles = [ExpectedMarkers.containing(run.candle_time(6), chart_timeframe)]
    before = _markers_shown(page, candles, "A drawn")
    unknown = [
        run.marker(5, "ghost text", "M5", "level-ghost", UPDATE),
        run.marker(4, "ghost", "M5", "level-ghost", HIDE),
    ]
    gateway.custom_events(run_id, unknown, publish=True)
    sentinel = [run.plain(3, "sentinel", "M5")]
    gateway.custom_events(run_id, sentinel, publish=True)
    candles.append(ExpectedMarkers.containing(run.candle_time(3), chart_timeframe))
    after_unknown = _markers_shown(page, candles, "the sentinel after the unknown actions")
    assert after_unknown.marker_texts[0] == before.marker_texts[0] == "A", after_unknown.marker_texts
    assert after_unknown.section_markers == before.section_markers, after_unknown.section_markers
    hidden = [run.marker(2, "A", "M5", "level-a", HIDE), run.marker(1, "A again", "M5", "level-a", UPDATE)]
    gateway.custom_events(run_id, hidden, publish=True)
    only_sentinel = candles[1:]
    shown = _markers_shown(page, only_sentinel, "only the sentinel after the hide of A")
    assert shown.marker_texts == ("sentinel",), f"an update after a hide drew a marker: {shown.marker_texts}"
    assert len(gateway.stored_events(run_id)) == 6, "the events were not all kept"
    reloaded = _picture_after_reload(page, run_id, only_sentinel)
    assert Picture(reloaded) == Picture(shown), f"live {Picture(shown)} != reloaded {Picture(reloaded)}"
    assert not reloaded.data_unavailable and "error" not in reloaded.section_markers.lower(), (
        reloaded.section_markers
    )
    page.traffic.verify()
