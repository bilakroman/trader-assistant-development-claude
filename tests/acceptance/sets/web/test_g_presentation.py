"""Marker presentation on the page (contract set 1.5.0): AC-I8-15..18, NC-I8-04 and AC-I9-17 (TD-21).

Written from acceptance-i8.md and ws-protocol.md ("Marker presentation", "Marker actions", "Which markers are
drawn"). The stub gateway stores the events a check builds (`run-custom-events`) and sends them as
`strategy_event` frames; every event is validated against strategy-event.schema.json when it is built. What is
drawn is read from the hidden lists of the page: one entry per drawn marker (a group is one).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import pytest

from acceptance.browser import BrowserSession, ChartPage, PageState
from acceptance.contracts import ContractValidator
from acceptance.jsontypes import JsonObject
from acceptance.markers import ExpectedMarkers, MarkerAssertions
from acceptance.webset import RunEvents, StubGateway

PAGE_LOAD_BUDGET_S = 10.0
HISTORY_CANDLES = 300
STATE_TIMEOUT_S = 10.0
CHART_ON_OPEN = "M1"
ABOVE, BELOW, CENTER = "above", "below", "center"
DEFAULT_LABEL = "●"
RED, GREEN, BLUE = "#ef4444", "#22c55e", "#0000ff"
MARKER, MESSAGE, BUY, SELL = "MARKER", "MESSAGE", "BUY", "SELL"
CREATE, UPDATE, HIDE = "create", "update", "hide"
VISIBILITY_ROUTE = ("M1", "M3", "M5", "M15", "H1")
# A timeframe the contract does not name (AC-I9-17).
UNKNOWN_TIMEFRAME = "H4"


@dataclass(frozen=True)
class Drawn:
    """One drawn marker as the hidden lists of the page show it."""

    candle_time: str
    label: str
    side: str
    colour: str
    tooltip: str

    @classmethod
    def all_of(cls, state: PageState) -> list[Drawn]:
        """The markers of a page state; lists of different lengths give no marker."""
        lists = (
            state.marker_candle_times,
            state.marker_labels,
            state.marker_sides,
            state.marker_colours,
            state.marker_tooltips,
        )
        if len({len(values) for values in lists}) != 1:
            return []
        return [
            cls(candle, label, side, colour.lower(), tooltip)
            for candle, label, side, colour, tooltip in zip(*lists, strict=True)
        ]


class Chart:
    """The page of one check with the run whose events it builds."""

    def __init__(self, page: ChartPage, run_id: str, gateway: StubGateway, events: RunEvents) -> None:
        """Use an opened page."""
        self.page = page
        self.run_id = run_id
        self.events = events
        self._gateway = gateway

    @classmethod
    def open(
        cls,
        browser: BrowserSession,
        gateway: StubGateway,
        validator: ContractValidator,
        timeframe: str = CHART_ON_OPEN,
    ) -> Chart:
        """A running run without candles to come and a page on the chart timeframe."""
        gateway.generator()
        run_id = gateway.running_run()
        page = browser.new_chart_page()
        page.open()
        page.wait_for(
            lambda s: (
                s.candle_count >= HISTORY_CANDLES
                and s.connection_status == "connected"
                and s.run_id == run_id
            ),
            PAGE_LOAD_BUDGET_S,
            "the chart with the run",
        )
        if timeframe != CHART_ON_OPEN:
            MarkerAssertions.select(page, timeframe)
        times = [str(c["open_time"]) for c in gateway.candles.history(timeframe)]
        return cls(page, run_id, gateway, RunEvents(run_id, times, validator))

    def publish(self, events: Sequence[JsonObject]) -> None:
        """Store the events and send them to the page."""
        self._gateway.custom_events(self.run_id, events, publish=True)

    def shows(self, expected: list[Drawn], description: str) -> PageState:
        """Wait until the drawn markers are exactly the expected ones, in order."""
        state = self.page.wait_for(lambda s: Drawn.all_of(s) == expected, STATE_TIMEOUT_S, description)
        assert self.page.snapshot().marker_count == len(expected), f"{description}: data-marker-count"
        return state

    def reload_shows(self, expected: list[Drawn], description: str) -> None:
        """Reload the page and require the same picture."""
        self.page.reload()
        self.page.wait_for(
            lambda s: s.candle_count >= HISTORY_CANDLES and s.run_id == self.run_id,
            PAGE_LOAD_BUDGET_S,
            "the reloaded chart",
        )
        self.shows(expected, f"{description}, after the reload")

    def drawn(self, count: int, description: str) -> list[Drawn]:
        """The markers once there are count of them."""
        state = self.page.wait_for(lambda s: len(Drawn.all_of(s)) == count, STATE_TIMEOUT_S, description)
        return Drawn.all_of(state)

    def reference_colour(self, candles_back: int) -> Drawn:
        """A MESSAGE marker: its colour is the neutral colour of markers without one."""
        self.publish([self.events.event(MESSAGE, candles_back, "reference", {})])
        return self.drawn(1, "the reference MESSAGE")[0]


@pytest.mark.kind("behaviour")
def test_AC_I8_15_position_label_colour_and_tooltip(
    browser: BrowserSession, gateway: StubGateway, validator: ContractValidator
) -> None:
    """above, below, center; label = symbol, else short name, else the default sign; colour as given; the
    tooltip has content.text; an empty string is shown as an absent field."""
    chart = Chart.open(browser, gateway, validator)
    events = chart.events
    reference = chart.reference_colour(12)
    neutral = reference.colour
    assert neutral not in (RED, GREEN, BLUE), f"the neutral colour is {neutral}"
    chart.publish(
        [
            events.event(
                MARKER,
                9,
                "first",
                {
                    "timeframe": CHART_ON_OPEN,
                    "marker_position": ABOVE,
                    "marker_symbol": "A",
                    "marker_text": "ignored",
                    "marker_color": GREEN.upper(),
                },
            ),
            events.event(
                MARKER,
                8,
                "second",
                {"marker_position": BELOW, "marker_text": "H1 low", "marker_color": RED},
            ),
            events.event(MARKER, 7, "third", {"marker_position": CENTER}),
            events.event(
                MARKER,
                6,
                "fourth",
                {"marker_position": "", "marker_symbol": "", "marker_text": "T", "marker_color": ""},
            ),
            events.event(MARKER, 5, "fifth", {}),
        ]
    )
    time_of = events.candle_time
    expected = [
        reference,
        Drawn(time_of(9), "A", ABOVE, GREEN, f"first ({CHART_ON_OPEN})"),
        Drawn(time_of(8), "H1 low", BELOW, RED, "second"),
        Drawn(time_of(7), DEFAULT_LABEL, CENTER, neutral, "third"),
        Drawn(time_of(6), "T", ABOVE, neutral, "fourth"),
        Drawn(time_of(5), DEFAULT_LABEL, ABOVE, neutral, "fifth"),
    ]
    chart.shows(expected, "position, label and colour")
    chart.reload_shows(expected, "position, label and colour")
    chart.page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I8_16_groups(browser: BrowserSession, gateway: StubGateway, validator: ContractValidator) -> None:
    """One candle, position and code: one marker of the earliest created, all texts on separate lines;
    another code, a parent code, another position or no code: separate markers."""
    chart = Chart.open(browser, gateway, validator, "M5")
    events = chart.events

    def marker(minutes: int, text: str, symbol: str, colour: str, **fields: str) -> JsonObject:
        details = {"marker_symbol": symbol, "marker_color": colour, **fields}
        return events.event(MARKER, 10, text, details, minutes=minutes)

    below_a = {"marker_position": BELOW, "marker_group": "lvl.a"}
    chart.publish(
        [
            # The later event_time is sent first: the earliest created is the leader, not the first sent.
            marker(2, "late", "L", BLUE, **below_a),
            marker(1, "early", "E", RED, **below_a),
            marker(3, "other code", "B", GREEN, marker_position=BELOW, marker_group="lvl.b"),
            marker(3, "parent code", "P", GREEN, marker_position=BELOW, marker_group="lvl"),
            marker(3, "other position", "U", GREEN, marker_position=ABOVE, marker_group="lvl.a"),
            marker(4, "no code one", "N", GREEN, marker_position=BELOW),
            marker(4, "no code two", "N", GREEN, marker_position=BELOW),
        ]
    )
    candle = events.candle_time(10)
    expected = [
        Drawn(candle, "E", BELOW, RED, "early\nlate"),
        Drawn(candle, "B", BELOW, GREEN, "other code"),
        Drawn(candle, "P", BELOW, GREEN, "parent code"),
        Drawn(candle, "U", ABOVE, GREEN, "other position"),
        Drawn(candle, "N", BELOW, GREEN, "no code one"),
        Drawn(candle, "N", BELOW, GREEN, "no code two"),
    ]
    chart.shows(expected, "the groups")
    chart.reload_shows(expected, "the groups")
    chart.page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I8_17_update_and_regrouping(
    browser: BrowserSession, gateway: StubGateway, validator: ContractValidator
) -> None:
    """A partial update keeps the other fields; an empty string replaces the value; a change of group or
    position and a hide redraw both groups; the order stays by creation; a reload gives the same picture."""
    chart = Chart.open(browser, gateway, validator)
    events = chart.events

    def action(marker_id: str, action_name: str, text: str, back: int, **fields: str) -> JsonObject:
        details = {"marker_id": marker_id, "marker_action": action_name, **fields}
        return events.event(MARKER, back, text, details)

    reference = chart.reference_colour(14)
    neutral = reference.colour
    group = {"marker_position": BELOW}
    chart.publish(
        [
            action("a", CREATE, "a1", 10, marker_group="g", marker_symbol="A", marker_color=RED, **group),
            action("b", CREATE, "b1", 10, marker_group="g", marker_symbol="B", marker_color=BLUE, **group),
            action("c", CREATE, "c1", 10, marker_group="h", marker_symbol="C", marker_color=GREEN, **group),
            action(
                "d",
                CREATE,
                "d1",
                8,
                marker_position=CENTER,
                marker_symbol="D",
                marker_text="DT",
                marker_color=RED,
            ),
        ]
    )
    first, second = events.candle_time(10), events.candle_time(8)
    ab = Drawn(first, "A", BELOW, RED, "a1\nb1")
    c = Drawn(first, "C", BELOW, GREEN, "c1")
    chart.shows(
        [reference, ab, c, Drawn(second, "D", CENTER, RED, "d1")],
        "the markers created",
    )
    # A partial update keeps position, symbol and short name; its own later time does not move the marker.
    chart.publish([action("d", UPDATE, "d2", 3, marker_color=BLUE)])
    chart.shows([reference, ab, c, Drawn(second, "D", CENTER, BLUE, "d2")], "a partial update")
    chart.publish([action("d", UPDATE, "d3", 3, marker_symbol="", marker_color="")])
    chart.shows([reference, ab, c, Drawn(second, "DT", CENTER, neutral, "d3")], "empty symbol and colour")
    chart.publish([action("d", UPDATE, "d4", 3, marker_position="")])
    d = Drawn(second, "DT", ABOVE, neutral, "d4")
    chart.shows([reference, ab, c, d], "an empty position")
    # A leaves g for h: A was created before C and leads h; B stays alone in g.
    chart.publish([action("a", UPDATE, "a2", 3, marker_group="h")])
    ac = Drawn(first, "A", BELOW, RED, "a2\nc1")
    b = Drawn(first, "B", BELOW, BLUE, "b1")
    moved = [reference, ac, b, d]
    chart.shows(moved, "a change of group")
    chart.reload_shows(moved, "a change of group")
    chart.publish([action("b", UPDATE, "b2", 3, marker_position=ABOVE)])
    b_above = Drawn(first, "B", ABOVE, BLUE, "b2")
    chart.shows([reference, ac, b_above, d], "a change of position")
    # Without A the group h is C alone, and C was created after B.
    chart.publish([action("a", HIDE, "a2", 3)])
    hidden = [reference, b_above, c, d]
    chart.shows(hidden, "a hide")
    chart.reload_shows(hidden, "a hide")
    chart.page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I8_18_visibility_by_chart_timeframe(
    browser: BrowserSession, gateway: StubGateway, validator: ContractValidator
) -> None:
    """On M1, M3, M5, M15 and H1: H1 and no timeframe everywhere, any other only on its own chart."""
    chart = Chart.open(browser, gateway, validator)
    events = chart.events
    # One event per timeframe, seven M1 candles apart and far enough back for a closed candle on every chart.
    timeframes: tuple[str | None, ...] = ("H1", "M5", "M3", "M15", "M1", None)
    built = [
        events.event(
            MARKER,
            150 - 7 * index,
            f"of {timeframe}",
            {"marker_symbol": f"S{index}", **({} if timeframe is None else {"timeframe": timeframe})},
        )
        for index, timeframe in enumerate(timeframes)
    ]
    chart.publish(built)

    def expected_on(chart_timeframe: str) -> list[tuple[str, str, str]]:
        return [
            (
                ExpectedMarkers.containing(str(event["event_time"]), chart_timeframe),
                str(event["details"]["marker_symbol"]),
                str(event["content"]["text"]) + ("" if timeframe is None else f" ({timeframe})"),
            )
            for event, timeframe in zip(built, timeframes, strict=True)
            if timeframe in (None, "H1", chart_timeframe)
        ]

    def shown(state: PageState) -> list[tuple[str, str, str]]:
        return [(drawn.candle_time, drawn.label, drawn.tooltip) for drawn in Drawn.all_of(state)]

    def check(chart_timeframe: str, description: str) -> None:
        wanted = expected_on(chart_timeframe)
        chart.page.wait_for(lambda s: shown(s) == wanted, STATE_TIMEOUT_S, description)

    for timeframe in VISIBILITY_ROUTE:
        if timeframe != CHART_ON_OPEN:
            MarkerAssertions.select(chart.page, timeframe)
        check(timeframe, f"the markers of {timeframe}")
    chart.page.reload()
    chart.page.wait_for(
        lambda s: s.chart_timeframe == VISIBILITY_ROUTE[-1] and s.candle_count > 0,
        PAGE_LOAD_BUDGET_S,
        "the reloaded chart",
    )
    check(VISIBILITY_ROUTE[-1], "the markers after the reload")
    chart.page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_NC_I8_04_marker_fields_on_other_types_are_ignored(
    browser: BrowserSession, gateway: StubGateway, validator: ContractValidator
) -> None:
    """A BUY, a SELL and a MESSAGE with all five fields are drawn as the same types without them."""
    chart = Chart.open(browser, gateway, validator)
    events = chart.events
    kinds: tuple[tuple[str, JsonObject], ...] = (
        (BUY, {"price": "1.10000"}),
        (SELL, {"price": "1.10000"}),
        (MESSAGE, {}),
    )
    chart.publish(
        [
            events.event(kind, 20 - index, f"plain {kind}", dict(extra))
            for index, (kind, extra) in enumerate(kinds)
        ]
    )
    plain = chart.drawn(len(kinds), "the events without marker fields")
    assert [marker.side for marker in plain] == [BELOW, ABOVE, ABOVE], plain
    assert [marker.label for marker in plain] == [f"plain {kind}" for kind, _ in kinds], plain
    fields = {
        "marker_position": CENTER,
        "marker_group": "g",
        "marker_symbol": "X",
        "marker_text": "short",
        "marker_color": BLUE,
    }
    # Two of each on one candle with one group code: they are never grouped.
    with_fields = [
        events.event(kind, 10 - index, f"{kind} {number}", {**extra, **fields})
        for index, (kind, extra) in enumerate(kinds)
        for number in (1, 2)
    ]
    chart.publish(with_fields)
    expected = list(plain)
    for event in with_fields:
        kind = str(event["type"])
        index = [name for name, _ in kinds].index(kind)
        text = str(event["content"]["text"])
        # The tooltip is that of the plain event of the type (BUY and SELL add the price), with this text.
        expected.append(
            Drawn(
                str(event["event_time"]),
                text,
                plain[index].side,
                plain[index].colour,
                plain[index].tooltip.replace(f"plain {kind}", text),
            )
        )
    assert all(marker.colour != BLUE for marker in expected), expected
    chart.shows(expected, "BUY, SELL and MESSAGE with marker fields")
    chart.reload_shows(expected, "BUY, SELL and MESSAGE with marker fields")
    chart.page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I9_17_an_update_with_an_empty_group_or_short_name_replaces_the_value(
    browser: BrowserSession, gateway: StubGateway, validator: ContractValidator
) -> None:
    """An empty marker_group splits the group (and is no group code of its own); an empty marker_text is
    drawn as absent: the label falls back to the default sign; a reload gives the same picture."""
    chart = Chart.open(browser, gateway, validator)
    events = chart.events

    def action(marker_id: str, action_name: str, text: str, back: int, **fields: str) -> JsonObject:
        details = {"marker_id": marker_id, "marker_action": action_name, **fields}
        return events.event(MARKER, back, text, details)

    grouped = {"marker_position": BELOW, "marker_group": "g"}
    chart.publish(
        [
            action("a", CREATE, "a1", 10, marker_symbol="A", marker_color=RED, **grouped),
            action("b", CREATE, "b1", 10, marker_symbol="B", marker_color=BLUE, **grouped),
            action("c", CREATE, "c1", 8, marker_position=CENTER, marker_text="DT", marker_color=GREEN),
        ]
    )
    first, second = events.candle_time(10), events.candle_time(8)
    c = Drawn(second, "DT", CENTER, GREEN, "c1")
    chart.shows([Drawn(first, "A", BELOW, RED, "a1\nb1"), c], "one group")
    chart.publish([action("b", UPDATE, "b2", 3, marker_group="")])
    b = Drawn(first, "B", BELOW, BLUE, "b2")
    chart.shows([Drawn(first, "A", BELOW, RED, "a1"), b, c], "an empty group splits the group")
    # Both without a group now: the empty string is not a code they share.
    chart.publish([action("a", UPDATE, "a2", 3, marker_group="")])
    a = Drawn(first, "A", BELOW, RED, "a2")
    chart.shows([a, b, c], "two markers with an empty group")
    chart.publish([action("c", UPDATE, "c2", 3, marker_text="")])
    fallen_back = [a, b, Drawn(second, DEFAULT_LABEL, CENTER, GREEN, "c2")]
    chart.shows(fallen_back, "an empty short name")
    chart.reload_shows(fallen_back, "empty group and short name")
    chart.page.traffic.verify()


@pytest.mark.kind("behaviour")
def test_AC_I9_17_an_unknown_timeframe_is_drawn_on_every_chart_timeframe(
    browser: BrowserSession, gateway: StubGateway, validator: ContractValidator
) -> None:
    """An event whose details.timeframe the page does not know is drawn on M1, M3, M5, M15 and H1."""
    chart = Chart.open(browser, gateway, validator)
    event = chart.events.event(MARKER, 150, "unknown", {"marker_symbol": "U"})
    # The traffic up to here is held against the contract; what follows carries a value outside it on purpose.
    chart.page.traffic.verify()
    event["details"]["timeframe"] = UNKNOWN_TIMEFRAME
    gateway.custom_events(chart.run_id, [event], publish=True, unknown_timeframe=True)

    def drawn_on(chart_timeframe: str) -> None:
        candle = ExpectedMarkers.containing(str(event["event_time"]), chart_timeframe)
        chart.page.wait_for(
            lambda s: [(d.candle_time, d.label) for d in Drawn.all_of(s)] == [(candle, "U")],
            STATE_TIMEOUT_S,
            f"the event of {UNKNOWN_TIMEFRAME} on {chart_timeframe}",
        )

    for timeframe in VISIBILITY_ROUTE:
        if timeframe != CHART_ON_OPEN:
            MarkerAssertions.select(chart.page, timeframe)
        drawn_on(timeframe)
    chart.page.reload()
    chart.page.wait_for(
        lambda s: s.chart_timeframe == VISIBILITY_ROUTE[-1] and s.candle_count > 0,
        PAGE_LOAD_BUDGET_S,
        "the reloaded chart",
    )
    drawn_on(VISIBILITY_ROUTE[-1])
