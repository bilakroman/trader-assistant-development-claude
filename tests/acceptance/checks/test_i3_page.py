"""Browser checks of iteration 3: AC-I3-08, 13, 14 and NC-I3-02, 08."""

from __future__ import annotations

import threading
import time
from urllib.parse import parse_qs, urlparse

from acceptance.bridge import HostBridge
from acceptance.browser import BrowserSession, ChartPage, PageState
from acceptance.candlereader import CandleComparison, CandleReader, SourceReader
from acceptance.config import Settings
from acceptance.contracts import ContractValidator
from acceptance.i3runs import CandlePrecision, EventMatcher, RunDriver
from acceptance.kafka import TopicTap
from acceptance.markers import MarkerAssertions
from acceptance.oracle import CsvFixture, StreamOracle
from acceptance.polling import Poller
from acceptance.rest import GatewayApi
from acceptance.runs import RunApi
from acceptance.stackconfig import StackConfig

PAGE_LOAD_BUDGET_S = 15.0
FRESH_WATCH_S = 10.0
FRESH_POLL_S = 0.5
TIMEFRAME_ROUTE = ("M1", "M5", "M15", "H1", "M1")  # the page opens on M1; four switches follow
BRIDGE_TIMEOUT_S = 240.0
STATE_TIMEOUT_S = 60.0
RECONNECT_TIMEOUT_S = 90.0
DEFAULT_PAGE_LIMIT = 300
CANDLES_TOPIC = "market.candles.v1"
QUIET_S = 5.0


def _open(browser: BrowserSession, timeframe: str | None = None) -> ChartPage:
    page = browser.new_chart_page()
    page.open()
    page.wait_for(
        lambda s: s.candle_count > 0 and s.connection_status == "connected", PAGE_LOAD_BUDGET_S, "the chart"
    )
    if timeframe is not None and timeframe != "M1":
        MarkerAssertions.select(page, timeframe)
    return page


def _page_equals_rest(page: ChartPage, reader: CandleReader, timeframe: str) -> PageState:
    def probe() -> PageState | None:
        state = page.state()
        latest = reader.latest(timeframe, 1)
        if not latest or state.chart_timeframe != timeframe:
            return None
        same = (state.last_open_time, state.last_close) == (latest[0]["open_time"], latest[0]["close"])
        return state if same else None

    return Poller(0.5).until(probe, STATE_TIMEOUT_S, f"the {timeframe} chart to equal REST")


def test_AC_I3_08(
    settings: Settings,
    validator: ContractValidator,
    api: GatewayApi,
    runs: RunApi,
    reader: CandleReader,
    stack_config: StackConfig,
) -> None:
    """Pages on M5 and H1 stay open to the end: the cursor moves, `finished` shows, freshness stays."""
    runs.ensure_stopped()
    sources = SourceReader(api)
    HostBridge(settings.run_dir / "bridge").request("market-data-restart", BRIDGE_TIMEOUT_S)
    with BrowserSession(settings.web_url, validator) as browser:
        pages = {"M5": _open(browser, "M5"), "H1": _open(browser, "H1")}
        for timeframe, page in pages.items():
            first = page.wait_for(
                lambda s: bool(s.replay_cursor_time), PAGE_LOAD_BUDGET_S, f"{timeframe}: replay-cursor"
            )
            moved = page.wait_for(
                lambda s, before=first.replay_cursor_time: (
                    bool(s.replay_cursor_time) and s.replay_cursor_time > before
                ),  # type: ignore[misc]
                PAGE_LOAD_BUDGET_S,
                f"{timeframe}: replay-cursor to advance",
            )
            assert moved.replay_cursor_time > first.replay_cursor_time
        Poller(0.5).until(
            lambda: True if sources.read()["state"] == "finished" else None, 300.0, "the replay to finish"
        )
        finished_at = time.monotonic()
        for timeframe, page in pages.items():
            page.wait_for(lambda s: s.replay_finished, STATE_TIMEOUT_S, f"{timeframe}: replay-finished")
        while time.monotonic() - finished_at < FRESH_WATCH_S:
            for timeframe, page in pages.items():
                state = page.state()
                assert state.freshness == "fresh", (
                    f"{timeframe}: data-freshness is {state.freshness} after the end of the data"
                )
                assert state.replay_finished and state.connection_status == "connected", state
            time.sleep(FRESH_POLL_S)
        for timeframe, page in pages.items():
            _page_equals_rest(page, reader, timeframe)
            page.traffic.verify()


def test_AC_I3_13(
    settings: Settings,
    validator: ContractValidator,
    api: GatewayApi,
    runs: RunApi,
    reader: CandleReader,
    oracle: StreamOracle,
    stack_config: StackConfig,
) -> None:
    """All four timeframes in replay mode: REST candles, source label, no gaps filled, markers."""
    driver = RunDriver(
        HostBridge(settings.run_dir / "bridge"), SourceReader(api), runs, stack_config.instrument
    )
    start = driver.start_after_restart()
    driver.wait_finished()
    matcher = EventMatcher(
        oracle.messages, stack_config.strategy, CandlePrecision.of(reader), stack_config.instrument
    )
    events, match = driver.events_matching(start.run_id, matcher, start)
    assert match.start_index is not None, (
        f"the stored events differ from the oracle: {match.closest_difference}"
    )
    with BrowserSession(settings.web_url, validator) as browser:
        page = _open(browser)
        state = page.wait_for(lambda s: bool(s.data_source), PAGE_LOAD_BUDGET_S, "source-label")
        _assert_source_label(state, stack_config.instrument)
        for index, timeframe in enumerate(TIMEFRAME_ROUTE):
            mark = 0 if index == 0 else page.traffic.request_mark()
            if index:
                MarkerAssertions.select(page, timeframe)
                time.sleep(1.0)
            requests = page.traffic.requests_since(mark)
            candle_requests = [
                r
                for r in requests
                if r[0] == "GET" and "/api/v1/candles" in r[1] and f"timeframe={timeframe}" in r[1]
            ]
            assert len(candle_requests) == 1, (
                f"{timeframe}: {len(candle_requests)} candle requests: {requests}"
            )
            if index:
                assert not [r for r in requests if "/events" in r[1]], (
                    f"{timeframe}: events were requested: {requests}"
                )
            history = reader.history(timeframe)
            shown = _page_equals_rest(page, reader, timeframe)
            limit = int(
                parse_qs(urlparse(candle_requests[0][1]).query).get("limit", [str(DEFAULT_PAGE_LIMIT)])[0]
            )
            assert shown.candle_count == min(len(history), limit), (
                f"{timeframe}: {shown.candle_count} candles on the chart, REST holds {len(history)} "
                f"(page limit {limit}): a gap was filled"
            )
            difference = (
                CandleComparison.difference(history, oracle.closed(timeframe)) if timeframe != "M1" else None
            )
            assert difference is None, f"{timeframe}: REST differs from the oracle: {difference}"
            MarkerAssertions.equal(page, timeframe, events, [str(c["open_time"]) for c in history])
            _assert_source_label(shown, stack_config.instrument)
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


def _assert_source_label(state: PageState, instrument: str) -> None:
    assert state.data_source == "histdata", f"data-source is {state.data_source!r}"
    assert state.data_instrument == instrument, f"data-instrument is {state.data_instrument!r}"
    assert "Historical data (histdata)" in state.source_label and instrument in state.source_label, (
        state.source_label
    )


def test_AC_I3_14(
    settings: Settings,
    validator: ContractValidator,
    api: GatewayApi,
    runs: RunApi,
    gbpusd: CsvFixture,
    stack_config: StackConfig,
) -> None:
    """The stack serves GBPUSD only: candles, run and page use it; EURUSD answers 404."""
    assert stack_config.instrument == "GBPUSD"
    reader = CandleReader(api, "GBPUSD")
    sources = SourceReader(api)
    driver = RunDriver(HostBridge(settings.run_dir / "bridge"), sources, runs, "GBPUSD")
    source = sources.read()
    assert (source["mode"], source["instrument"]) == ("replay", "GBPUSD"), source
    other = CandleReader(api, "EURUSD").reply("M1", limit="5")
    assert (other.status_code, other.body.get("code")) == (404, "NOT_FOUND"), (
        f"EURUSD candles: {other.status_code} {other.body}"
    )
    refused = runs.start("EURUSD")
    assert (refused.status_code, refused.body.get("code")) == (404, "NOT_FOUND"), (
        f"run on EURUSD: {refused.status_code} {refused.body}"
    )
    start = driver.start_after_restart()
    driver.wait_finished()
    served = reader.history("M1")
    difference = CandleComparison.difference(served, gbpusd.rows)
    assert difference is None, f"GBPUSD M1 candles differ from the fixture: {difference}"
    expected = StreamOracle(gbpusd.rows)
    for timeframe in ("M5", "M15", "H1"):
        difference = CandleComparison.difference(reader.history(timeframe), expected.closed(timeframe))
        assert difference is None, f"GBPUSD {timeframe}: {difference}"
    matcher = EventMatcher(
        expected.messages, stack_config.strategy, len(str(served[-1]["close"]).split(".")[1]), "GBPUSD"
    )
    events, match = driver.events_matching(start.run_id, matcher, start)
    run = runs.get(start.run_id)
    assert run["instrument"] == "GBPUSD", f"the run is on {run['instrument']}"
    assert all(e["details"]["instrument"] == "GBPUSD" for e in events), f"events: {events[:2]}"
    assert match.start_index is not None, (
        f"the events of the GBPUSD run differ from the oracle: {match.closest_difference}"
    )
    with BrowserSession(settings.web_url, validator) as browser:
        page = _open(browser)
        state = page.wait_for(lambda s: bool(s.data_instrument), PAGE_LOAD_BUDGET_S, "source-label")
        _assert_source_label(state, "GBPUSD")
        _page_equals_rest(page, reader, "M1")
        page.traffic.verify()


def test_NC_I3_02(
    settings: Settings, validator: ContractValidator, api: GatewayApi, stack_config: StackConfig
) -> None:
    """REPLAY_START_TIME after the last candle: finished at once, no cursor, nothing published."""
    tap = TopicTap(settings.kafka_bootstrap, CANDLES_TOPIC, from_beginning=False)
    tap.start()
    try:
        source = SourceReader(api).read()
        assert source["state"] == "finished" and "cursor_time" not in source, f"source: {source}"
        assert (source["mode"], source["source"]) == ("replay", "histdata"), source
        with BrowserSession(settings.web_url, validator) as browser:
            page = browser.new_chart_page()
            page.open()
            page.wait_for(lambda s: s.replay_finished, PAGE_LOAD_BUDGET_S, "replay-finished")
        time.sleep(QUIET_S)
        assert not tap.records(), f"{len(tap.records())} candles were published"
    finally:
        tap.stop()


def _stop_and_start_gateway(bridge: HostBridge) -> None:
    bridge.request("gateway-stop", BRIDGE_TIMEOUT_S)
    bridge.request("gateway-start", BRIDGE_TIMEOUT_S)


def test_NC_I3_08(
    settings: Settings,
    validator: ContractValidator,
    api: GatewayApi,
    runs: RunApi,
    reader: CandleReader,
    stack_config: StackConfig,
) -> None:
    """The gateway is stopped during the replay and started again: the page reconnects and catches up."""
    bridge = HostBridge(settings.run_dir / "bridge")
    runs.ensure_stopped()
    bridge.request("market-data-restart", BRIDGE_TIMEOUT_S)
    with BrowserSession(settings.web_url, validator) as browser:
        page = _open(browser)
        before = page.wait_for(lambda s: bool(s.replay_cursor_time), PAGE_LOAD_BUDGET_S, "replay-cursor")
        trigger = threading.Thread(target=_stop_and_start_gateway, args=(bridge,))
        trigger.start()
        seen: set[str] = set()
        deadline = time.monotonic() + RECONNECT_TIMEOUT_S
        while time.monotonic() < deadline:
            status = page.state().connection_status
            seen.add(status)
            if status == "connected" and "reconnecting" in seen and not trigger.is_alive():
                break
            time.sleep(0.25)
        trigger.join()
        assert "reconnecting" in seen and page.state().connection_status == "connected", (
            f"statuses seen: {sorted(seen)}"
        )
        _page_equals_rest(page, reader, "M1")
        after = page.wait_for(
            lambda s: bool(s.replay_cursor_time) and s.replay_cursor_time > before.replay_cursor_time,
            STATE_TIMEOUT_S,
            "replay-cursor to continue",
        )
        assert after.replay_cursor_time > before.replay_cursor_time
        page.traffic.verify()
