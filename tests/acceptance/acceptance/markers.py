"""What the chart must draw for stored events: the candle that contains each event (D-046), the type and the side."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from acceptance.browser import ChartPage, PageState
from acceptance.jsontypes import JsonObject
from acceptance.oracle import MINUTES, format_utc, parse_utc

SWITCH_TIMEOUT_S = 15.0
SIDE_BELOW = "below"
SIDE_ABOVE = "above"


@dataclass(frozen=True)
class DrawnMarker:
    """One event as the page must show it."""

    event_time: str
    candle_time: str
    event_type: str
    side: str


class ExpectedMarkers:
    """The markers of a list of stored events on one timeframe, limited to the candles the chart holds."""

    def __init__(self, events: list[JsonObject], timeframe: str, chart_candle_times: set[str]) -> None:
        """chart_candle_times are the open_time values of the candles the chart shows."""
        self._events = events
        self._timeframe = timeframe
        self._candles = chart_candle_times

    @staticmethod
    def containing(event_time: str, timeframe: str) -> str:
        """open_time of the candle of the timeframe whose interval contains the event time."""
        moment = parse_utc(event_time)
        minutes = MINUTES[timeframe]
        epoch_minutes = int(moment.timestamp()) // 60
        start = moment - timedelta(minutes=epoch_minutes % minutes)
        return format_utc(start.astimezone(timezone.utc))

    def markers(self) -> list[DrawnMarker]:
        """The events that have a candle on the chart, in event order."""
        result = []
        for event in self._events:
            candle = self.containing(str(event["event_time"]), self._timeframe)
            if candle not in self._candles:
                continue
            kind = str(event["type"])
            result.append(
                DrawnMarker(str(event["event_time"]), candle, kind, SIDE_BELOW if kind == "BUY" else SIDE_ABOVE)
            )
        return result


class MarkerAssertions:
    """Compares the hidden marker elements of the page with the expectation."""

    @staticmethod
    def select(page: ChartPage, timeframe: str) -> PageState:
        """Press the timeframe button and wait until the chart shows it."""
        page.click(f"timeframe-{timeframe}")
        return page.wait_for(
            lambda s: s.chart_timeframe == timeframe and s.candle_count > 0 and s.pressed_timeframes == (timeframe,),
            SWITCH_TIMEOUT_S,
            f"the chart on {timeframe}",
        )

    @staticmethod
    def equal(page: ChartPage, timeframe: str, events: list[JsonObject], rest_candle_times: list[str]) -> PageState:
        """marker-times, marker-candle-times, marker-types and marker-sides equal what the stored events require."""
        holder: dict[str, list[DrawnMarker]] = {}

        def probe(state: PageState) -> bool:
            loaded = set(rest_candle_times[-state.candle_count :]) if state.candle_count else set()
            holder["expected"] = ExpectedMarkers(events, timeframe, loaded).markers()
            expected = holder["expected"]
            return (
                list(state.marker_times) == [m.event_time for m in expected]
                and list(state.marker_candle_times) == [m.candle_time for m in expected]
                and list(state.marker_types) == [m.event_type for m in expected]
                and list(state.marker_sides) == [m.side for m in expected]
            )

        try:
            return page.wait_for(probe, SWITCH_TIMEOUT_S, f"{timeframe}: markers equal the stored events")
        except AssertionError as failure:
            expected = holder.get("expected", [])
            state = page.state()
            raise AssertionError(
                f"{timeframe}: page markers times={list(state.marker_times)[:6]} candles={list(state.marker_candle_times)[:6]} "
                f"types={list(state.marker_types)[:6]} sides={list(state.marker_sides)[:6]} "
                f"({len(state.marker_times)} drawn); expected {[(m.event_time, m.event_type, m.side) for m in expected][:6]} "
                f"({len(expected)})"
            ) from failure


def floor_to(moment: datetime, timeframe: str) -> datetime:
    """The start of the timeframe interval that contains the moment."""
    minutes = MINUTES[timeframe]
    return moment - timedelta(minutes=int(moment.timestamp()) // 60 % minutes)
