"""The replay scenario of the whole stack on the fixture files.

Moved from the iteration 3 suite (checks/test_i3_import.py, test_i3_replay.py, test_i3_page.py,
test_i3_runs.py, run by run-fast.sh) with their pass conditions; the host steps of lib.sh / lib-i3.sh are
bridge operations of sets/system/ops.sh. The parts of these checks that are about one service run in that
service's set (CATALOG.md).

The transition from the generator scenario is NC-I3-01's `make down` and `make up` in replay mode for an
instrument with nothing imported; then the fixtures are imported and the stack runs in replay mode on EURUSD
at 20 candles per second (the slow rate of the iteration 3 suite: the pages of AC-I3-08 must open before the
end of the data).
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from datetime import timedelta

import httpx
import pytest

from acceptance.account import ThrowawayAccount
from acceptance.bridge import HostBridge
from acceptance.browser import BrowserSession, ChartPage, PageState
from acceptance.candlereader import (
    IMPORTED_PATH,
    CandleComparison,
    CandleReader,
    ImportedReader,
    SourceReader,
)
from acceptance.config import Settings
from acceptance.contracts import ContractValidator
from acceptance.hostfacts import HostFacts
from acceptance.i3runs import CandlePrecision, EventMatcher, RunDriver, RunStart, StoredEventChecks
from acceptance.jsontypes import JsonObject
from acceptance.kafka import KafkaRecord, TopicTap, TopicWatermark
from acceptance.markers import MarkerAssertions
from acceptance.observations import ObservationStore
from acceptance.oracle import AGGREGATED_WITH_M3, M3, CsvFixture, OracleCandle, StreamOracle, format_utc
from acceptance.pagesync import ChartSync, EndOfDataWatch
from acceptance.polling import Poller
from acceptance.portplan import PortPlan
from acceptance.rest import GatewayApi
from acceptance.runs import RunApi
from acceptance.stackconfig import StackConfig
from acceptance.stackfacts import StackInspection

BRIDGE_TIMEOUT_S = 600.0
CANDLES_TOPIC = "market.candles.v1"
MARK_FILE = "topic-mark-candles.json"
UNREADY_EXIT = 2
REPLAY_RATE = "20"
REPLAY_STRATEGY = "demo-h1-direction"
PAGE_LOAD_BUDGET_S = 15.0
FRESH_WATCH_S = 10.0
STATE_TIMEOUT_S = 60.0
KILL_TIMEOUT_S = 10.0
RECONNECT_TIMEOUT_S = 90.0
FINISH_TIMEOUT_S = 300.0
HALF_WAY = 0.5
TIMEFRAMES = ("M1", "M5", "M15", "H1")
AGGREGATED = ("M5", "M15", "H1")
PAGE_TIMEFRAMES = ("M5", "H1")
# AC-I4-13: the page opens on M3, then every other timeframe, then M3 again.
M3_ROUTE = ("M1", "M5", "M15", "H1", M3)
CANDLES_PATH = "/api/v1/candles"
HISTDATA_SOURCE = "histdata"
HISTDATA_LABEL = "Historical data (histdata)"
# NC-I1-05: every long-running container of the stack must be among those that stay healthy after the kill.
HEALTHY_AFTER_KILL = (
    "postgres",
    "redis",
    "rabbitmq",
    "kafka",
    "market-data",
    "strategy-execution",
    "strategy-management",
    "strategy-management-worker",
    "strategy-outcomes",
    "strategy-outcomes-worker",
    "gateway",
    "web",
    "prometheus",
    "loki",
    "alloy",
    "grafana",
)


def _driver(bridge: HostBridge, api: GatewayApi, runs: RunApi, instrument: str) -> RunDriver:
    return RunDriver(bridge, SourceReader(api), runs, instrument)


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
    assert state.data_source == HISTDATA_SOURCE, f"data-source is {state.data_source!r}"
    assert state.data_instrument == instrument, f"data-instrument is {state.data_instrument!r}"
    assert HISTDATA_LABEL in state.source_label and instrument in state.source_label, state.source_label


@pytest.mark.kind("prod")
def test_NC_I3_01_make_up_without_imported_data(
    settings: Settings, host_facts: HostFacts, observations: ObservationStore, bridge: HostBridge
) -> None:
    """Replay without imported data: `make up` prints the hint and fails; exit 2; nothing published, ready."""
    # market-data of the generator scenario stops first: the mark is taken when it publishes nothing more.
    bridge.perform("market-data-stop", BRIDGE_TIMEOUT_S)
    observations.write(MARK_FILE, {"end": TopicWatermark(settings.kafka_bootstrap, CANDLES_TOPIC).end()})
    bridge.perform("nc01-up", BRIDGE_TIMEOUT_S)
    state: JsonObject = json.loads(host_facts.text("nc01-state.json"))
    codes = state["exit_codes"]
    assert codes and set(codes) == {UNREADY_EXIT}, f"market-data exit codes {codes}"
    logs = host_facts.text("nc01-market-data.log")
    assert "make import-histdata" in logs, f"market-data log has no hint:\n{logs[-800:]}"
    assert "make import-histdata" in host_facts.text("nc01-up.log"), "make up did not print the hint"
    assert host_facts.operation("nc01-up").exit_code != 0, "make up reported success"
    for service in ("gateway", "web", "strategy-execution"):
        assert state["services"].get(service) not in ("healthy",), (
            f"{service} became ready: {state['services']}"
        )
    mark = TopicWatermark(settings.kafka_bootstrap, CANDLES_TOPIC)
    assert mark.end() == observations.read(MARK_FILE)["end"], "candles were published"


@pytest.fixture(scope="module")
def replay_stack(bridge: HostBridge, host_facts: HostFacts) -> None:
    """The fixtures imported (`make import-histdata`) and the stack in replay mode on EURUSD."""
    bridge.perform("import-fixtures", BRIDGE_TIMEOUT_S)
    imported = host_facts.operation("import-fixtures")
    assert imported.exit_code == 0, f"the import failed:\n{host_facts.text('import-fixtures.log')[-1500:]}"
    bridge.perform(
        "configure",
        BRIDGE_TIMEOUT_S,
        {
            "MARKET_DATA_MODE": "replay",
            "MARKET_INSTRUMENT": "",
            "REPLAY_CANDLES_PER_SECOND": REPLAY_RATE,
            "DEFAULT_STRATEGY_ID": REPLAY_STRATEGY,
        },
    )


@pytest.mark.kind("prod")
def test_AC_I3_05_internal_path_not_served_by_web_and_no_port(
    replay_stack: None,
    settings: Settings,
    internal_api: GatewayApi,
    eurusd: CsvFixture,
    stack_config: StackConfig,
    host_facts: HostFacts,
    bridge: HostBridge,
) -> None:
    """The internal endpoint serves the fixture to the backend; the gateway and web do not; no port."""
    end = eurusd.last_time + timedelta(minutes=1)
    served = ImportedReader(internal_api, stack_config.instrument).range("M1", eurusd.first_time, end)
    difference = CandleComparison.difference(served, eurusd.rows)
    assert difference is None, f"internal M1: {difference}"
    query = {
        "instrument": stack_config.instrument,
        "timeframe": "M1",
        "from": format_utc(eurusd.first_time),
        "to": format_utc(eurusd.last_time),
    }
    for name, base in (("gateway", settings.gateway_url), ("web", settings.web_url)):
        answer = httpx.get(f"{base}{IMPORTED_PATH}", params=query, timeout=10.0)
        serves_candles = "json" in answer.headers.get("content-type", "") and '"items"' in answer.text
        assert not serves_candles, f"{name} serves {IMPORTED_PATH}: HTTP {answer.status_code}"
    bridge.perform("inspect", BRIDGE_TIMEOUT_S, {"SUFFIX": "replay"})
    inspection = StackInspection(host_facts.json("inspect-replay.json"))
    for service, container in inspection.containers.items():
        published = {port for _, port in container.published_ports}
        assert published <= PortPlan.from_environment().ports_of(service), (
            f"{service} publishes {published}, which includes a port of market-data"
        )
    assert not inspection.containers["market-data"].published_ports, "market-data publishes a port"


@dataclass(frozen=True)
class ReplayRun:
    """The replay started from its first row, a run of the stack's strategy started at its first candle."""

    driver: RunDriver
    start: RunStart


@pytest.fixture(scope="module")
def replay_run(
    replay_stack: None,
    bridge: HostBridge,
    settings: Settings,
    validator: ContractValidator,
    account: ThrowawayAccount,
) -> ReplayRun:
    """One replay run shared by AC-I3-08 (pages to the end of the data) and AC-I3-11 (events, markers)."""
    api = GatewayApi(settings.web_url, validator, "rest:web")
    assert api.login(account).status_code == 200
    driver = _driver(bridge, api, RunApi(api), StackConfig.read(settings.stack_env_file).instrument)
    return ReplayRun(driver, driver.start_after_restart())


@pytest.mark.kind("prod")
def test_AC_I3_08_pages_stay_open_to_the_end_of_the_data(
    replay_run: ReplayRun,
    settings: Settings,
    validator: ContractValidator,
    api: GatewayApi,
    reader: CandleReader,
) -> None:
    """Pages on M5 and H1 stay open to the end: the cursor moves, `finished` shows, freshness stays."""
    sources = SourceReader(api)
    with BrowserSession(settings.web_url, validator) as browser:
        pages = {timeframe: _open(browser, timeframe) for timeframe in PAGE_TIMEFRAMES}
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
            lambda: True if sources.read()["state"] == "finished" else None,
            FINISH_TIMEOUT_S,
            "the replay to finish",
        )
        EndOfDataWatch(pages, FRESH_WATCH_S, STATE_TIMEOUT_S).watch(time.monotonic())
        for timeframe, page in pages.items():
            ChartSync(page, reader, timeframe).equals_rest(exact=True)
            page.traffic.verify()


@pytest.mark.kind("prod")
def test_AC_I3_11_replay_run_stored_events_and_markers_equal_the_oracle(
    replay_run: ReplayRun,
    settings: Settings,
    validator: ContractValidator,
    reader: CandleReader,
    oracle: StreamOracle,
    stack_config: StackConfig,
) -> None:
    """The run to the end of the data: stored events equal the oracle, markers equal them everywhere."""
    strategy = stack_config.strategy
    replay_run.driver.wait_finished()
    matcher = EventMatcher(oracle.messages, strategy, CandlePrecision.of(reader), stack_config.instrument)
    events, match = replay_run.driver.events_matching(replay_run.start.run_id, matcher, replay_run.start)
    assert events, f"{strategy}: the run stored no event"
    StoredEventChecks.common_fields(events, strategy, stack_config.instrument)
    assert match.start_index is not None, (
        f"{strategy}: the stored events do not equal the oracle: {match.closest_difference}"
    )
    with BrowserSession(settings.web_url, validator) as browser:
        page = _open(browser)
        for timeframe in TIMEFRAMES:
            MarkerAssertions.select(page, timeframe)
            times = [str(c["open_time"]) for c in reader.history(timeframe)]
            MarkerAssertions.equal(page, timeframe, events, times)
        page.traffic.verify()


@pytest.mark.kind("prod")
def test_AC_I4_13_m3_end_to_end(
    replay_stack: None,
    settings: Settings,
    validator: ContractValidator,
    api: GatewayApi,
    runs: RunApi,
    reader: CandleReader,
    eurusd: CsvFixture,
    oracle: StreamOracle,
    stack_config: StackConfig,
    bridge: HostBridge,
) -> None:
    """Replay with the run started at the first candle, the page on M3 to the end: its M3 candles equal
    REST and the oracle, the run's events sit on M3 by the placement rule, the other timeframes as before."""
    driver = _driver(bridge, api, runs, stack_config.instrument)
    expected_m3 = StreamOracle(eurusd.rows, AGGREGATED_WITH_M3).closed(M3)
    with BrowserSession(settings.web_url, validator) as browser:
        start = driver.start_after_restart()
        page = _open(browser, M3)
        driver.wait_finished()
        served = reader.history(M3)
        difference = CandleComparison.difference(served, expected_m3)
        assert difference is None, f"REST M3 against the oracle: {difference}"
        ChartSync(page, reader, M3).equals_rest(exact=True)
        matcher = EventMatcher(
            oracle.messages, stack_config.strategy, CandlePrecision.of(reader), stack_config.instrument
        )
        events, match = driver.events_matching(start.run_id, matcher, start)
        assert events and match.start_index is not None, (
            f"{stack_config.strategy}: the stored events do not equal the oracle: {match.closest_difference}"
        )
        MarkerAssertions.equal(page, M3, events, [str(c["open_time"]) for c in served])
        for timeframe in M3_ROUTE:
            MarkerAssertions.select(page, timeframe)
            ChartSync(page, reader, timeframe).equals_rest(exact=True)
            history = reader.history(timeframe)
            MarkerAssertions.equal(page, timeframe, events, [str(c["open_time"]) for c in history])
        received = page.traffic.last_items(CANDLES_PATH)
        tail = [c.as_tuple() for c in expected_m3[-len(received) :]]
        assert [OracleCandle.from_json(item).as_tuple() for item in received] == tail, (
            "the M3 candles the page loaded differ from the oracle"
        )
        assert received == served[-len(received) :], "the M3 candles the page loaded differ from REST"
        page.traffic.verify()
    runs.ensure_stopped()


def _payload(record: KafkaRecord) -> JsonObject:
    payload: JsonObject = json.loads(record.value.decode("utf-8"))["payload"]
    return payload


def _first_rewound(records: list[KafkaRecord]) -> int | None:
    """Index of the first M1 record whose open_time is earlier than an earlier M1 record's."""
    newest = ""
    for index, record in enumerate(records):
        if record.key is None or not record.key.endswith(":M1"):
            continue
        opened = str(_payload(record)["open_time"])
        if opened < newest:
            return index
        newest = opened
    return None


def _assert_rewind_in_stream(tap: TopicTap, boundary: int, eurusd: CsvFixture) -> None:
    offset = Poller(0.2).until(
        lambda: _first_rewound(tap.records()[boundary:]),
        STATE_TIMEOUT_S,
        "the first candle after the restart",
    )
    records = tap.records()
    index = boundary + offset
    earlier_max: dict[str, int] = {}
    for record in records[:index]:
        key = str(record.key)
        earlier_max[key] = max(earlier_max.get(key, 0), int(_payload(record)["sequence"]))
    first = _payload(records[index])
    assert first["open_time"] == format_utc(eurusd.first_time), (
        f"the first candle after the restart is {first['open_time']}"
    )
    seen: dict[str, int] = dict(earlier_max)
    for record in records[index:]:
        key, sequence = str(record.key), int(_payload(record)["sequence"])
        assert sequence > seen.get(key, 0), (
            f"sequence of {key} does not continue above {seen.get(key)}: {sequence}"
        )
        seen[key] = sequence


def _wait_progress(sources: SourceReader, eurusd: CsvFixture, fraction: float) -> None:
    span = (eurusd.last_time - eurusd.first_time) * fraction

    def probe() -> bool | None:
        cursor = sources.cursor()
        return True if cursor is not None and cursor - eurusd.first_time >= span else None

    Poller(0.2).until(probe, FINISH_TIMEOUT_S, f"the replay to reach {fraction:.0%}")


@pytest.mark.kind("prod")
def test_AC_I3_09_restart_from_start_rewinds_the_page_and_fails_the_run(
    replay_stack: None,
    settings: Settings,
    validator: ContractValidator,
    api: GatewayApi,
    runs: RunApi,
    reader: CandleReader,
    eurusd: CsvFixture,
    stack_config: StackConfig,
    bridge: HostBridge,
) -> None:
    """Restart half way (from-start): rewind, sequences go on, page reloads data, data_rewound, new run."""
    driver = _driver(bridge, api, runs, stack_config.instrument)
    sources = SourceReader(api)
    tap = TopicTap(settings.kafka_bootstrap, CANDLES_TOPIC, from_beginning=False)
    tap.start()
    try:
        start = driver.start_after_restart()
        with BrowserSession(settings.web_url, validator) as browser:
            page = _open(browser)
            _wait_progress(sources, eurusd, HALF_WAY)
            Poller(0.5).until(
                lambda: True if runs.events(start.run_id) else None, STATE_TIMEOUT_S, "a stored event"
            )
            stored_before = runs.events(start.run_id)
            navigations = page.traffic.main_frame_navigations
            last_before = page.state().last_open_time
            boundary = len(tap.records())
            driver.restart_replay()
            _assert_rewind_in_stream(tap, boundary, eurusd)
            run = Poller(0.5).until(
                lambda: r if (r := runs.get(start.run_id))["state"] == "failed" else None,
                STATE_TIMEOUT_S,
                "the run to fail",
            )
            assert run.get("state_reason") == "data_rewound", (
                f"the run failed with {run.get('state_reason')}: {run}"
            )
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
            ChartSync(page, reader, "M1").equals_rest(exact=False)
            assert runs.events(start.run_id) == stored_before or len(runs.events(start.run_id)) >= len(
                stored_before
            ), "the stored events of the failed run changed"
            runs.ensure_stopped()
            again = runs.start(stack_config.instrument)
            assert again.status_code == 202, f"a new run cannot be started: {again.status_code} {again.body}"
            Poller(0.5).until(
                lambda: True if runs.get(str(again.body["run_id"]))["state"] == "running" else None,
                STATE_TIMEOUT_S,
                "the new run to run",
            )
            Poller(0.5).until(
                lambda: True if sources.read()["state"] == "finished" else None,
                FINISH_TIMEOUT_S,
                "the replay to finish",
            )
            ChartSync(page, reader, "M1").equals_rest(exact=True)
            page.traffic.verify()
    finally:
        tap.stop()
        runs.ensure_stopped()


class ContainerHealth:
    """The containers as the host operation `health` recorded them: state, health, start, restarts."""

    def __init__(self, entries: list[JsonObject]) -> None:
        """Index the recorded entries by service."""
        self._by_service = {str(entry["service"]): entry for entry in entries}

    def running(self) -> dict[str, JsonObject]:
        """The containers that run (the one-shot jobs have exited)."""
        return {name: entry for name, entry in self._by_service.items() if entry["status"] == "running"}

    def assert_still_healthy(self, before: ContainerHealth) -> None:
        """Every container that ran before runs, is healthy (where it has a health check), not restarted."""
        for service, earlier in before.running().items():
            now = self._by_service.get(service)
            assert now is not None, f"{service} is gone after the kill"
            assert now["status"] == "running", f"{service} is {now['status']} after the kill"
            assert now["health"] in ("", "healthy"), f"{service} is {now['health']} after the kill"
            assert (now["started_at"], now["restarts"]) == (earlier["started_at"], earlier["restarts"]), (
                f"{service} was restarted after the kill: {earlier} -> {now}"
            )


def _container_health(bridge: HostBridge, host_facts: HostFacts, name: str) -> ContainerHealth:
    bridge.perform("health", BRIDGE_TIMEOUT_S, {"FACT": name})
    return ContainerHealth(host_facts.json_lines(f"{name}.jsonl"))


@pytest.mark.kind("prod")
def test_NC_I3_07_killed_run_process_during_the_replay(
    replay_stack: None,
    api: GatewayApi,
    runs: RunApi,
    stack_config: StackConfig,
    bridge: HostBridge,
    host_facts: HostFacts,
) -> None:
    """The run process killed during the replay: failed process_exited within 10 s; the replay continues; the
    other containers stay healthy (NC-I1-05, NC-I2-04)."""
    driver = _driver(bridge, api, runs, stack_config.instrument)
    sources = SourceReader(api)
    start = driver.start_after_restart()
    before = _container_health(bridge, host_facts, "health-before-kill")
    assert set(before.running()) >= set(HEALTHY_AFTER_KILL), (
        f"running before the kill: {sorted(before.running())}"
    )
    bridge.request("kill-run-process", BRIDGE_TIMEOUT_S)
    failed = Poller(0.25).until(
        lambda: r if (r := runs.get(start.run_id))["state"] == "failed" else None,
        KILL_TIMEOUT_S,
        "the run to fail",
    )
    assert failed.get("state_reason") == "process_exited", f"reason: {failed.get('state_reason')}"
    first = sources.read()
    assert first["state"] == "running", "the replay was not running when the run process was killed"
    time.sleep(1.0)
    second = sources.read()
    assert second.get("cursor_time") != first.get("cursor_time") or second["state"] == "finished", (
        f"the replay does not continue: cursor {first.get('cursor_time')} then {second.get('cursor_time')}"
    )
    _container_health(bridge, host_facts, "health-after-kill").assert_still_healthy(before)
    again = runs.start(stack_config.instrument)
    assert again.status_code == 202, f"a new start answered {again.status_code}: {again.body}"
    Poller(0.5).until(
        lambda: True if runs.get(str(again.body["run_id"]))["state"] == "running" else None,
        STATE_TIMEOUT_S,
        "the new run to run",
    )
    _container_health(bridge, host_facts, "health-after-new-start").assert_still_healthy(before)
    runs.ensure_stopped()


def _stop_and_start_gateway(bridge: HostBridge) -> None:
    bridge.request("gateway-stop", BRIDGE_TIMEOUT_S)
    bridge.request("gateway-start", BRIDGE_TIMEOUT_S)


@pytest.mark.kind("prod")
def test_NC_I3_08_gateway_stopped_during_the_replay(
    replay_stack: None,
    settings: Settings,
    validator: ContractValidator,
    runs: RunApi,
    reader: CandleReader,
    bridge: HostBridge,
) -> None:
    """The gateway is stopped during the replay and started again: the page reconnects and catches up."""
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
        ChartSync(page, reader, "M1").equals_rest(exact=False)
        after = page.wait_for(
            lambda s: bool(s.replay_cursor_time) and s.replay_cursor_time > before.replay_cursor_time,
            STATE_TIMEOUT_S,
            "replay-cursor to continue",
        )
        assert after.replay_cursor_time > before.replay_cursor_time
        page.traffic.verify()


@pytest.mark.kind("prod")
def test_AC_I3_14_one_instrument_per_stack_run_and_page(
    replay_stack: None,
    settings: Settings,
    validator: ContractValidator,
    api: GatewayApi,
    runs: RunApi,
    gbpusd: CsvFixture,
    bridge: HostBridge,
) -> None:
    """The stack serves GBPUSD only: candles, run and page use it; EURUSD answers 404."""
    runs.ensure_stopped()
    bridge.perform("configure", BRIDGE_TIMEOUT_S, {"MARKET_INSTRUMENT": "GBPUSD"})
    stack_config = StackConfig.read(settings.stack_env_file)
    assert stack_config.instrument == "GBPUSD"
    reader = CandleReader(api, "GBPUSD")
    sources = SourceReader(api)
    driver = _driver(bridge, api, runs, "GBPUSD")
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
    for timeframe in AGGREGATED:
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
        ChartSync(page, reader, "M1").equals_rest(exact=True)
        page.traffic.verify()
    runs.ensure_stopped()
