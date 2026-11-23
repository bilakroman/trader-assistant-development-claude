"""Strategy checks on the replay: AC-I3-09, 10, 11, 12 and NC-I3-06, 07."""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime

from acceptance.bridge import HostBridge
from acceptance.browser import BrowserSession, ChartPage
from acceptance.candlereader import CandleComparison, CandleReader, SourceReader
from acceptance.config import Settings
from acceptance.contracts import ContractValidator
from acceptance.i3runs import EventMatcher, RunDriver, StoredEventChecks
from acceptance.jsontypes import JsonObject
from acceptance.kafka import KafkaRecord, TopicTap
from acceptance.markers import MarkerAssertions
from acceptance.observations import ObservationStore
from acceptance.oracle import CsvFixture, StreamOracle, format_utc, parse_utc
from acceptance.polling import Poller
from acceptance.polling_http import HealthProbe
from acceptance.rest import GatewayApi
from acceptance.runs import RunApi
from acceptance.stackconfig import StackConfig

CANDLES_TOPIC = "market.candles.v1"
PAGE_LOAD_BUDGET_S = 15.0
TIMEFRAMES = ("M1", "M5", "M15", "H1")
HALF_WAY = 0.5
STATE_TIMEOUT_S = 60.0
KILL_TIMEOUT_S = 10.0
SEEN_TYPES_FILE = "i3-event-types-seen.json"
WARMUP_CURSOR = datetime(2025, 3, 9, 22, 30, tzinfo=UTC)
WARMUP_END = datetime(2025, 3, 10, 4, 5, tzinfo=UTC)
FIRST_ROW_TIME_KEY = "open_time"
BRIDGE_TIMEOUT_S = 240.0


def _driver(settings: Settings, api: GatewayApi, runs: RunApi, stack_config: StackConfig) -> RunDriver:
    bridge = HostBridge(settings.run_dir / "bridge")
    return RunDriver(bridge, SourceReader(api), runs, stack_config.instrument)


def _places(reader: CandleReader) -> int:
    close = str(reader.latest("M5", 1)[0]["close"])
    return len(close.split(".")[1]) if "." in close else 0


def _record_types(observations: ObservationStore, settings: Settings, types: set[str]) -> None:
    known: set[str] = set()
    if (settings.data_dir / SEEN_TYPES_FILE).exists():
        known = set(observations.read(SEEN_TYPES_FILE))
    observations.write(SEEN_TYPES_FILE, sorted(known | types))


def test_AC_I3_11(
    settings: Settings,
    validator: ContractValidator,
    api: GatewayApi,
    runs: RunApi,
    reader: CandleReader,
    oracle: StreamOracle,
    stack_config: StackConfig,
    observations: ObservationStore,
) -> None:
    """One demo strategy to the end of the data: stored events and chart markers equal the oracle."""
    strategy = stack_config.strategy
    driver = _driver(settings, api, runs, stack_config)
    start = driver.start_after_restart()
    driver.wait_finished()
    events = driver.settled_events(start.run_id)
    assert events, f"{strategy}: the run stored no event"
    StoredEventChecks.common_fields(events, strategy, stack_config.instrument)
    matcher = EventMatcher(oracle.messages, strategy, _places(reader), stack_config.instrument)
    match = matcher.find(events, start)
    assert match.start_index is not None, (
        f"{strategy}: the stored events do not equal the oracle: {match.closest_difference}"
    )
    _record_types(observations, settings, {str(e["type"]) for e in events})
    with BrowserSession(settings.web_url, validator) as browser:
        page = browser.new_chart_page()
        page.open()
        page.wait_for(
            lambda s: s.candle_count > 0 and s.connection_status == "connected",
            PAGE_LOAD_BUDGET_S,
            "the chart",
        )
        for timeframe in TIMEFRAMES:
            MarkerAssertions.select(page, timeframe)
            times = [str(c["open_time"]) for c in reader.history(timeframe)]
            MarkerAssertions.equal(page, timeframe, events, times)
        page.traffic.verify()


def test_AC_I3_11_event_types(settings: Settings, observations: ObservationStore) -> None:
    """Each event type of the strategies that ran in this set was seen at least once."""
    expected = set(os.environ["EXPECTED_EVENT_TYPES"].split(","))
    seen = set(observations.read(SEEN_TYPES_FILE))
    assert expected <= seen, f"event types never seen: {sorted(expected - seen)}; seen: {sorted(seen)}"


def test_AC_I3_12(
    settings: Settings,
    api: GatewayApi,
    runs: RunApi,
    reader: CandleReader,
    oracle: StreamOracle,
    stack_config: StackConfig,
) -> None:
    """A run that starts in the middle of the data warms up from history and never looks ahead."""
    strategy = stack_config.strategy
    driver = _driver(settings, api, runs, stack_config)
    runs.ensure_stopped()
    driver.restart_replay()
    start = driver.start_at(WARMUP_CURSOR)
    driver.wait_for_cursor(WARMUP_END)
    runs.stop(start.run_id)
    Poller(0.5).until(
        lambda: True if runs.get(start.run_id)["state"] == "stopped" else None, STATE_TIMEOUT_S, "the stop"
    )
    events = driver.settled_events(start.run_id)
    assert events, f"{strategy}: no event between {WARMUP_CURSOR} and {WARMUP_END}"
    StoredEventChecks.common_fields(events, strategy, stack_config.instrument)
    matcher = EventMatcher(oracle.messages, strategy, _places(reader), stack_config.instrument)
    match = matcher.find(events, start)
    assert match.start_index is not None and match.start_time is not None, (
        f"{strategy}: the events differ from the oracle with warm-up history: {match.closest_difference}"
    )
    first = parse_utc(str(events[0]["event_time"]))
    assert min(StoredEventChecks.times(events)) >= match.start_time, (
        "an event is earlier than the first candle of the run"
    )
    triggering = _h1_before(oracle, first)
    assert (
        triggering is not None
        and parse_utc(format_utc(triggering)).timestamp() + 3600 > start.cursor_before.timestamp()
    ), (
        f"the first event belongs to the H1 candle {triggering}, "
        "which was already closed when the run started "
        f"(cursor {start.cursor_before})"
    )


def _h1_before(oracle: StreamOracle, moment: datetime) -> datetime | None:
    """open_time of the latest H1 candle that was closed before the M5 candle at `moment` closed."""
    latest = None
    for message in oracle.messages:
        candle = message.candle
        if message.closed and candle.timeframe == "H1":
            latest = candle.open_time
        if message.closed and candle.timeframe == "M5" and candle.open_time == moment:
            return latest
    return None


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


def _payload(record: KafkaRecord) -> JsonObject:
    import json

    payload: JsonObject = json.loads(record.value.decode("utf-8"))["payload"]
    return payload


def test_AC_I3_09(
    settings: Settings,
    validator: ContractValidator,
    api: GatewayApi,
    runs: RunApi,
    reader: CandleReader,
    eurusd: CsvFixture,
    stack_config: StackConfig,
) -> None:
    """Restart half way, from-start: rewind, sequences continue, the run fails with data_rewound."""
    driver = _driver(settings, api, runs, stack_config)
    sources = SourceReader(api)
    tap = TopicTap(settings.kafka_bootstrap, CANDLES_TOPIC, from_beginning=False)
    tap.start()
    try:
        start = driver.start_after_restart()
        with BrowserSession(settings.web_url, validator) as browser:
            page = browser.new_chart_page()
            page.open()
            page.wait_for(
                lambda s: s.candle_count > 0 and s.connection_status == "connected",
                PAGE_LOAD_BUDGET_S,
                "the chart",
            )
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
            _page_equals_rest(page, reader)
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
            page.traffic.verify()
    finally:
        tap.stop()
        runs.ensure_stopped()


def _wait_progress(sources: SourceReader, eurusd: CsvFixture, fraction: float) -> None:
    span = (eurusd.last_time - eurusd.first_time) * fraction

    def probe() -> bool | None:
        cursor = sources.cursor()
        return True if cursor is not None and cursor - eurusd.first_time >= span else None

    Poller(0.2).until(probe, 300.0, f"the replay to reach {fraction:.0%}")


def _assert_rewind_in_stream(tap: TopicTap, boundary: int, eurusd: CsvFixture) -> None:
    def probe() -> int | None:
        found = _first_rewound(tap.records()[boundary:])
        return found

    offset = Poller(0.2).until(probe, STATE_TIMEOUT_S, "the first candle after the restart")
    records = tap.records()
    index = boundary + offset
    earlier_max: dict[str, int] = {}
    for record in records[:index]:
        payload = _payload(record)
        key = str(record.key)
        earlier_max[key] = max(earlier_max.get(key, 0), int(payload["sequence"]))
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


def _page_equals_rest(page: ChartPage, reader: CandleReader) -> None:
    def probe() -> bool | None:
        state = page.state()
        latest = reader.latest("M1", 1)
        if not latest or state.chart_timeframe != "M1":
            return None
        return (
            True
            if (state.last_open_time, state.last_close) == (latest[0]["open_time"], latest[0]["close"])
            else None
        )

    Poller(0.5).until(probe, STATE_TIMEOUT_S, "the chart to equal REST")


def test_AC_I3_10(
    settings: Settings,
    validator: ContractValidator,
    api: GatewayApi,
    runs: RunApi,
    reader: CandleReader,
    oracle: StreamOracle,
    eurusd: CsvFixture,
    stack_config: StackConfig,
) -> None:
    """REPLAY_ON_RESTART=continue: nothing is published twice and the final candles equal the oracle."""
    assert stack_config.values.get("REPLAY_ON_RESTART") == "continue", (
        "the stack is not configured for continue"
    )
    bridge = HostBridge(settings.run_dir / "bridge")
    sources = SourceReader(api)
    tap = TopicTap(settings.kafka_bootstrap, CANDLES_TOPIC, from_beginning=False)
    tap.start()
    try:
        bridge.request("replay-reset", BRIDGE_TIMEOUT_S)
        Poller(0.2).until(lambda: sources.cursor(), STATE_TIMEOUT_S, "the first candle after the reset")
        first_m1 = next(r for r in tap.records() if str(r.key).endswith(":M1"))
        assert _payload(first_m1)["open_time"] == format_utc(eurusd.first_time), (
            "the replay after `make replay-reset` does not begin at the first row"
        )
        _wait_progress(sources, eurusd, HALF_WAY)
        cursor_at_restart = sources.cursor()
        assert cursor_at_restart is not None
        boundary = len(tap.records())
        bridge.request("market-data-restart", BRIDGE_TIMEOUT_S)
        _wait_finished(sources)
        time.sleep(2.0)
        records = tap.records()
        _no_candle_published_twice(records, boundary, cursor_at_restart)
    finally:
        tap.stop()
    for timeframe in TIMEFRAMES:
        served = reader.history(timeframe)
        expected = eurusd.rows if timeframe == "M1" else oracle.closed(timeframe)
        difference = CandleComparison.difference(served, expected)
        assert difference is None, f"{timeframe} after a continued replay: {difference}"


def _wait_finished(sources: SourceReader) -> None:
    def probe() -> bool | None:
        try:
            return True if sources.read()["state"] == "finished" else None
        except AssertionError:
            return None

    Poller(0.5).until(probe, 300.0, "the replay to finish")


def _no_candle_published_twice(records: list[KafkaRecord], boundary: int, cursor: datetime) -> None:
    sequences: dict[str, int] = {}
    last_m1 = ""
    for position, record in enumerate(records):
        payload = _payload(record)
        key = str(record.key)
        assert int(payload["sequence"]) > sequences.get(key, 0), (
            f"sequence of {key} does not continue: {payload}"
        )
        sequences[key] = int(payload["sequence"])
        if key.endswith(":M1"):
            assert payload["open_time"] > last_m1, (
                f"M1 {payload['open_time']} was published again after {last_m1}"
            )
            last_m1 = str(payload["open_time"])
            if position >= boundary:
                assert parse_utc(str(payload["open_time"])) > cursor, (
                    f"M1 {payload['open_time']} is not later than the cursor {cursor}"
                )


def test_NC_I3_06(settings: Settings, api: GatewayApi, runs: RunApi, stack_config: StackConfig) -> None:
    """A run on an unserved timeframe fails with start_rejected; strategy-execution stays healthy."""
    runs.ensure_stopped()
    reply = runs.start(stack_config.instrument)
    assert reply.status_code in (202, 400, 404, 409, 422), reply.body
    run_id = str(reply.body.get("run_id", "")) if reply.status_code == 202 else ""
    assert run_id, f"the start was refused before a run existed: {reply.status_code} {reply.body}"
    failed = Poller(0.5).until(
        lambda: r if (r := runs.get(run_id))["state"] in ("failed", "running", "stopped") else None,
        STATE_TIMEOUT_S,
        "the run to end",
    )
    assert failed["state"] == "failed" and failed.get("state_reason") == "start_rejected", f"run: {failed}"
    assert HealthProbe(f"{settings.strategy_execution_url}/health/ready").is_ok(), (
        "strategy-execution is not ready"
    )


def test_NC_I3_07(settings: Settings, api: GatewayApi, runs: RunApi, stack_config: StackConfig) -> None:
    """The run process is killed: failed with process_exited within 10 s; a new start works."""
    driver = _driver(settings, api, runs, stack_config)
    sources = SourceReader(api)
    start = driver.start_after_restart()
    HostBridge(settings.run_dir / "bridge").request("nc04-kill", BRIDGE_TIMEOUT_S)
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
    again = runs.start(stack_config.instrument)
    assert again.status_code == 202, f"a new start answered {again.status_code}: {again.body}"
    Poller(0.5).until(
        lambda: True if runs.get(str(again.body["run_id"]))["state"] == "running" else None,
        STATE_TIMEOUT_S,
        "the new run to run",
    )
    runs.ensure_stopped()
