"""Chart checks with a browser: AC-I2-05, 10, 11, 20, 21."""

from __future__ import annotations

import threading
import time
from datetime import timedelta
from decimal import Decimal

from acceptance.account import ThrowawayAccount
from acceptance.bridge import HostBridge
from acceptance.browser import BrowserSession, ChartPage, PageState
from acceptance.config import DeployDefaults, Settings
from acceptance.contracts import ContractValidator
from acceptance.jsontypes import JsonObject
from acceptance.polling import Poller
from acceptance.rest import GatewayApi
from acceptance.runs import INSTRUMENT, RunApi, aggregate, format_time, parse_time

PAGE_LOAD_BUDGET_S = 10.0
HISTORY_CANDLES = 300
BRIDGE_TIMEOUT_S = 240.0
SWITCH_TIMEOUT_S = 10.0
FRESH_AFTER_RESTART_S = 20.0
UNAVAILABLE_AFTER_FAILURE_INTERVALS = 4
CLEARED_AFTER_HEALTHY_S = 20.0
UPDATES_PER_CANDLE = 4
MARKER_WAIT_S = 90.0
RECONNECT_TIMEOUT_S = 90.0
EQUAL_TO_REST_TIMEOUT_S = 15.0
FLOOD_FRAMES = 40
MARKER_EVENT_TYPE = "MARKER"
CYCLE = ("M15", "M1", "M5")
CANDLE_SLACK = 2
# D-052: the name the browser reports for Europe/Kyiv; the axis labels are checked manually (D-051).
KYIV_NAMES = ("Europe/Kyiv", "Europe/Kiev")
M1_PER_M5 = 5
M1_PER_M15 = 15
CANDLE_WINDOW = {"M5": timedelta(minutes=5), "M15": timedelta(minutes=15), "M1": timedelta(minutes=1)}
REST_LIMIT = 1000


def _candles(api: GatewayApi, timeframe: str, limit: int) -> list[JsonObject]:
    reply = api.call(
        "GET",
        "/api/v1/candles",
        params={"instrument": INSTRUMENT, "timeframe": timeframe, "limit": str(limit)},
    )
    assert reply.status_code == 200, reply.body
    return reply.items


def _select(page: ChartPage, timeframe: str) -> PageState:
    page.click(f"timeframe-{timeframe}")
    return page.wait_for(
        lambda s: (
            s.chart_timeframe == timeframe
            and s.pressed_timeframes == (timeframe,)
            and s.candle_count >= HISTORY_CANDLES
        ),
        SWITCH_TIMEOUT_S,
        f"the {timeframe} chart with 300 candles",
    )


def _window_start(moment: str, timeframe: str) -> str:
    minutes = int(CANDLE_WINDOW[timeframe].total_seconds() // 60)
    parsed = parse_time(moment)
    return format_time(parsed - timedelta(minutes=parsed.minute % minutes, seconds=parsed.second))


def _marker_events(runs: RunApi, run_id: str) -> list[JsonObject]:
    return [
        e
        for e in runs.events(run_id)
        if e["type"] == MARKER_EVENT_TYPE and e["details"]["instrument"] == INSTRUMENT
    ]


def test_AC_I2_05(settings: Settings, validator: ContractValidator, api: GatewayApi) -> None:
    """M5, M15, M1 show >= 300 candles; closed M5/M15 candles equal their M1 aggregation; M5 is live."""
    interval_s = settings.candle_interval_s
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page()
        page.open()
        page.wait_for(
            lambda s: s.candle_count >= HISTORY_CANDLES and s.chart_timeframe == "M1",
            PAGE_LOAD_BUDGET_S,
            "M1 chart",
        )
        for timeframe in ("M5", "M15", "M1"):
            first = _select(page, timeframe)
            watch_s = 4 * interval_s if timeframe == "M1" else M1_PER_M5 * interval_s
            closes = {first.last_close}
            deadline = time.monotonic() + watch_s
            last = first
            while time.monotonic() < deadline:
                last = page.state()
                closes.add(last.last_close)
                time.sleep(0.25)
            assert last.candle_count >= HISTORY_CANDLES, f"{timeframe}: {last.candle_count} candles"
            if timeframe == "M5":
                assert len(closes) >= 2, "the last M5 candle did not update while M1 candles closed"
        page.traffic.verify()
    m1 = _candles(api, "M1", REST_LIMIT)
    for timeframe, size in (("M5", M1_PER_M5), ("M15", M1_PER_M15)):
        closed = [c for c in _candles(api, timeframe, 20) if c["is_closed"]][-3:]
        assert len(closed) == 3, f"fewer than 3 closed {timeframe} candles"
        for candle in closed:
            start = parse_time(candle["open_time"])
            parts = [c for c in m1 if start <= parse_time(c["open_time"]) < start + CANDLE_WINDOW[timeframe]]
            assert len(parts) == size and all(c["is_closed"] for c in parts), (
                f"{timeframe} {candle['open_time']}: {len(parts)} M1 candles"
            )
            expected = aggregate(parts)
            actual = tuple(str(Decimal(candle[f])) for f in ("open", "high", "low", "close"))
            assert actual == tuple(str(Decimal(v)) for v in expected), (
                f"{timeframe} {candle['open_time']}: {actual} != {expected}"
            )


def test_AC_I2_20(settings: Settings, validator: ContractValidator, api: GatewayApi, runs: RunApi) -> None:
    """Markers equal the run's events on M5, M15, M1, M5, placed per D-046, one request per switch."""
    run = runs.ensure_running(minimum_events=2)
    run_id = str(run["run_id"])

    def check(page: ChartPage, timeframe: str) -> None:
        events = _marker_events(runs, run_id)
        expected_times = [str(e["event_time"]) for e in events]
        expected_candles = [_window_start(t, timeframe) for t in expected_times]
        state = page.wait_for(
            lambda s: list(s.marker_times) == expected_times, SWITCH_TIMEOUT_S, f"{timeframe}: marker-times"
        )
        assert list(state.marker_candle_times) == expected_candles, (
            f"{timeframe}: {state.marker_candle_times} != {expected_candles}"
        )
        assert len(state.marker_labels) == len(expected_times), f"{timeframe}: labels {state.marker_labels}"

    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page()
        page.open()
        page.wait_for(lambda s: s.candle_count >= HISTORY_CANDLES, PAGE_LOAD_BUDGET_S, "300 candles")
        known = len(_marker_events(runs, run_id))
        page.wait_for(lambda s: len(s.marker_times) >= known, PAGE_LOAD_BUDGET_S, "the stored markers")
        sequence = ["M5", "M15", "M1", "M5"]
        position = 0
        deadline = time.monotonic() + MARKER_WAIT_S
        published_during = False
        while time.monotonic() < deadline and not (position >= len(sequence) and published_during):
            timeframe = (
                sequence[position]
                if position < len(sequence)
                else CYCLE[(position - len(sequence)) % len(CYCLE)]
            )
            mark = page.traffic.request_mark()
            _select(page, timeframe)
            Poller(0.5).until(
                lambda since=mark: True if page.traffic.requests_since(since) else None,  # type: ignore[misc]
                SWITCH_TIMEOUT_S,
                f"the request of the switch to {timeframe}",
            )
            time.sleep(1.0)
            requests = page.traffic.requests_since(mark)
            candles = [r for r in requests if r[0] == "GET" and "/api/v1/candles" in r[1]]
            events_requests = [r for r in requests if "/events" in r[1]]
            assert len(candles) == 1, f"{timeframe}: {len(candles)} candle requests: {requests}"
            assert not events_requests, f"{timeframe}: events were requested again: {events_requests}"
            check(page, timeframe)
            published_during = len(_marker_events(runs, run_id)) > known
            position += 1
            if position >= len(sequence) and not published_during:
                time.sleep(5.0)
        assert published_during, "no marker was published while the timeframe was switched"
        page.traffic.verify()


def _reconnect_cycle(page: ChartPage, trigger: threading.Thread | None) -> set[str]:
    """Poll the status until it was reconnecting and is connected again; return the statuses seen."""
    seen: set[str] = set()
    deadline = time.monotonic() + RECONNECT_TIMEOUT_S
    while time.monotonic() < deadline:
        status = page.state().connection_status
        seen.add(status)
        if status == "connected" and "reconnecting" in seen and (trigger is None or not trigger.is_alive()):
            return seen
        time.sleep(0.25)
    raise AssertionError(f"the page did not reconnect; statuses seen: {sorted(seen)}")


def _equals_rest_and_events(
    page: ChartPage, api: GatewayApi, runs: RunApi, run_id: str, since: float, interval_s: float
) -> None:
    def probe() -> bool | None:
        rest = _candles(api, "M1", HISTORY_CANDLES)
        state = page.state()
        return (
            True
            if (state.last_open_time, state.last_close) == (rest[-1]["open_time"], rest[-1]["close"])
            else None
        )

    Poller(1.0).until(probe, EQUAL_TO_REST_TIMEOUT_S, "the chart to equal the REST candles")
    state = page.state()
    # which cannot be more than the candles opened since the outage ended: a larger count means duplicates.
    # which cannot be more than the candles that opened since the outage ended: a larger count means duplicates.
    opened_since = int((time.monotonic() - since) / interval_s) + CANDLE_SLACK
    assert HISTORY_CANDLES <= state.candle_count <= HISTORY_CANDLES + opened_since, (
        f"{state.candle_count} candles after reconnecting, at most {HISTORY_CANDLES + opened_since} expected"
    )
    expected = [str(e["event_time"]) for e in _marker_events(runs, run_id)]
    page.wait_for(
        lambda s: list(s.marker_times) == expected,
        SWITCH_TIMEOUT_S,
        "marker-times equal to the stored events",
    )
    assert len(set(expected)) == len(expected)


def test_AC_I2_10(
    settings: Settings,
    validator: ContractValidator,
    api: GatewayApi,
    runs: RunApi,
    bridge: HostBridge,
    account: ThrowawayAccount,
) -> None:
    """A gateway restart and a forced buffer overflow end in a reconnect without reload and the same data."""
    run = runs.ensure_running(minimum_events=1)
    run_id = str(run["run_id"])
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page(capture_sockets=True)
        page.open()
        page.wait_for(
            lambda s: s.candle_count >= HISTORY_CANDLES and s.connection_status == "connected",
            PAGE_LOAD_BUDGET_S,
            "the chart",
        )
        page.mark_as_loaded()
        finished: list[float] = []

        def restart_gateway() -> None:
            bridge.request("ac10-restart-gateway", BRIDGE_TIMEOUT_S)
            finished.append(time.monotonic())

        trigger = threading.Thread(target=restart_gateway)
        trigger.start()
        try:
            _reconnect_cycle(page, trigger)
        finally:
            trigger.join()
        assert page.is_same_document(), "the page was reloaded after the gateway restart"
        _equals_rest_and_events(page, api, runs, run_id, finished[0], settings.candle_interval_s)
        page.traffic.verify()

    bridge.request("ac10-small-buffer", BRIDGE_TIMEOUT_S)
    try:
        fresh_api = GatewayApi(settings.web_url, validator, "rest:web")
        fresh_api.login(account)
        with BrowserSession(settings.web_url, validator) as browser:
            page = browser.new_chart_page(capture_sockets=True)
            page.open()
            page.wait_for(
                lambda s: s.candle_count >= HISTORY_CANDLES and s.connection_status == "connected",
                PAGE_LOAD_BUDGET_S,
                "the chart",
            )
            page.mark_as_loaded()
            flooded_at = time.monotonic()
            page.flood_socket(FLOOD_FRAMES)
            _reconnect_cycle(page, None)
            assert page.is_same_document(), "the page was reloaded after the overflow"
            _equals_rest_and_events(page, fresh_api, runs, run_id, flooded_at, settings.candle_interval_s)
            page.traffic.verify()
    finally:
        bridge.request("ac10-default-buffer", BRIDGE_TIMEOUT_S)


def test_AC_I2_11(settings: Settings, validator: ContractValidator, bridge: HostBridge) -> None:
    """With market-data stopped for 4 x T the data-unavailable state appears and clears without a reload."""
    interval_s = settings.candle_interval_s
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page()
        page.open()
        page.wait_for(
            lambda s: s.candle_count >= HISTORY_CANDLES and s.connection_status == "connected",
            PAGE_LOAD_BUDGET_S,
            "the chart",
        )
        page.mark_as_loaded()
        bridge.request("ac11-stop-market-data", BRIDGE_TIMEOUT_S)
        stopped_at = time.monotonic()
        try:
            page.click("timeframe-M5")
            page.wait_for(
                lambda s: s.data_unavailable,
                UNAVAILABLE_AFTER_FAILURE_INTERVALS * interval_s,
                "data-unavailable after a failing request",
            )
            remaining = UNAVAILABLE_AFTER_FAILURE_INTERVALS * interval_s - (time.monotonic() - stopped_at)
            if remaining > 0:
                time.sleep(remaining)
        finally:
            bridge.request("ac11-start-market-data", BRIDGE_TIMEOUT_S)
        page.wait_for(
            lambda s: not s.data_unavailable and s.candle_count >= HISTORY_CANDLES,
            CLEARED_AFTER_HEALTHY_S,
            "data-unavailable to clear",
        )
        assert page.is_same_document() and page.traffic.main_frame_navigations == 1, "the page was reloaded"


def test_AC_I2_21(
    settings: Settings,
    validator: ContractValidator,
    api: GatewayApi,
    runs: RunApi,
    bridge: HostBridge,
    deploy_defaults: DeployDefaults,
) -> None:
    """Section errors stay local, freshness turns delayed, the timeframe is remembered, the zone is shown."""
    update_interval_s = settings.candle_interval_s / UPDATES_PER_CANDLE
    runs.ensure_running(minimum_events=1)
    with BrowserSession(settings.web_url, validator) as browser:
        # (a) strategy-outcomes down: only the markers section fails.
        bridge.request("ac21-stop-outcomes", BRIDGE_TIMEOUT_S)
        try:
            page = browser.new_chart_page()
            page.open()
            state = page.wait_for(
                lambda s: s.candle_count >= HISTORY_CANDLES and s.section_markers == "error",
                PAGE_LOAD_BUDGET_S + 20.0,
                "the markers section in error",
            )
            assert state.section_chart == "ok" and state.section_run == "ok", (
                f"other sections affected: {state}"
            )
            moving = page.wait_for(lambda s: s.last_close != state.last_close, 10.0, "candles to move")
            assert moving.connection_status == "connected"
            assert not state.stop_disabled and state.start_disabled, f"run buttons: {state}"
            page.click("run-stop")
            page.wait_for(lambda s: s.run_state == "stopped", 20.0, "the run to stop")
            page.wait_for(lambda s: not s.start_disabled, 5.0, "start to be enabled")
            page.click("run-start")
            started = page.wait_for(
                lambda s: s.run_state in ("starting", "running") and s.section_chart == "ok",
                15.0,
                "the run to start",
            )
            assert started.section_run == "ok"
        finally:
            bridge.request("ac21-start-outcomes", BRIDGE_TIMEOUT_S)
        page.mark_as_loaded()
        page.wait_for(lambda s: s.section_markers == "ok", 60.0, "the markers section to recover")
        run_id = page.state().run_id
        stored = Poller(1.0).until(
            lambda: [e["event_time"] for e in _marker_events(runs, run_id)] or None,
            90.0,
            "an event of the new run",
        )
        page.wait_for(lambda s: list(s.marker_times) == stored, 30.0, "markers to appear without a reload")
        assert page.is_same_document()
        page.traffic.verify()
        # (b) market-data paused while the WebSocket stays open.
        page.wait_for(lambda s: s.freshness == "fresh", 10.0, "fresh data")
        bridge.request("ac21-stop-market-data", BRIDGE_TIMEOUT_S)
        try:
            delayed = page.wait_for(lambda s: s.freshness == "delayed", 4 * update_interval_s, "delayed data")
            assert delayed.connection_status == "connected", delayed
        finally:
            bridge.request("ac21-start-market-data", BRIDGE_TIMEOUT_S)
        page.wait_for(lambda s: s.freshness == "fresh", FRESH_AFTER_RESTART_S, "fresh data after the restart")
        # (c) the timeframe survives a reload.
        _select(page, "M15")
        page.reload()
        page.wait_for(
            lambda s: s.chart_timeframe == "M15" and s.pressed_timeframes == ("M15",),
            PAGE_LOAD_BUDGET_S,
            "the chart on M15",
        )
    # (d) the browser's time zone.
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page(timezone_id="Europe/Kyiv")
        page.open()
        shown = page.wait_for(
            lambda s: s.time_zone != "" and s.candle_count >= HISTORY_CANDLES, PAGE_LOAD_BUDGET_S, "the zone"
        )
        assert shown.time_zone in KYIV_NAMES, shown.time_zone
