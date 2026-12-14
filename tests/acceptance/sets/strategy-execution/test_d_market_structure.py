"""Checks of the strategy-execution set for the strategy `market-structure` (AC-I7-08; docs/acceptance-i7.md).

A run of `market-structure` (main timeframe M1, extra M3, M5, H1) starts in the middle of the oracle's
stream: the warm-up reads the month before the start from the market-data stub, the live candles are
published straight to `market.candles.v1`, and the events are read from `strategy.events.v1`. Every event is
validated against the current event schema by `RunEventStream`; here the fields of the module are checked:
`event_time` is the minute of the event (MS-39, MS-40), `details.timeframe` is the timeframe the event
relates to, `marker_id` and `marker_action` are present on every event, and an `update` or a `hide` names a
marker created before it in the same run (streams.md, events rule 6).

AC-I8-13 (TD-17, docs/acceptance-i8.md): the same strategy, with one M5 version held back until its deadline
has passed and published afterwards; `/metrics` and the `version incident` log lines of the run agree by
kind and timeframe.

AC-I9-10 (market-structure.md MS-43, MS-44): every `create` has the symbol, position, colour and group of its
row and no `marker_text`; an `update` or a `hide` carries none of them. The row is taken from the description
of the marker (MS-47: unchanged) and, for a liquidity, from the trend at the end of its `marker_id`. The
events are validated against the current event schema (contract set 1.6.0) by `RunEventStream`, as everywhere
here.

AC-I9-12: the candles stop for longer than any deadline of the run and go on. The set has no market-data: the
pause is the silence of the test's publisher. Both this run and the run without a pause publish one M1 minute
with its aggregates at a steady pace, so that the deadlines (a fraction of the interval, MS-33) are far longer
than the spread inside one minute.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from collections import Counter
from collections.abc import Sequence
from datetime import datetime, timedelta

import httpx
import pytest

from acceptance.account import SecretFiles
from acceptance.bridge import HostBridge
from acceptance.candlefeed import CANDLES_TOPIC, CandleFeed
from acceptance.contracts import ContractValidator
from acceptance.executorset import ExecutorRun, ManagementPlayer, MarketPlayer, RunEventStream
from acceptance.hostfacts import HostFacts
from acceptance.jsontypes import JsonObject
from acceptance.kafka import KafkaCredentials, KafkaPublisher
from acceptance.oracle import (
    AGGREGATED_WITH_M3,
    M1,
    CsvFixture,
    OracleMessage,
    StreamOracle,
    parse_utc,
)
from acceptance.polling import Poller
from acceptance.setconfig import SetSettings
from acceptance.stubclient import StubClient

INSTRUMENT = "EURUSD"
STRATEGY_ID = "market-structure"
MAIN_TIMEFRAME = "M1"
MARKED_TIMEFRAMES = {"H1", "M5", "M3"}
MARKER_ACTIONS = {"create", "update", "hide"}
RUNNING_WITHIN_S = 60.0
STOPPED_WITHIN_S = 10.0
EVENTS_TIMEOUT_S = 120.0
# 20 closed H1 candles of the fixture precede the start (the ATR needs 14); the live part is four hours.
START_AFTER = datetime.fromisoformat("2025-03-10T18:00:00+00:00")
END_AFTER = datetime.fromisoformat("2025-03-10T22:00:00+00:00")
MARKER_ID_PATTERN = re.compile(r"^(H1|M5|M3):")
FIXTURE = "EURUSD_M1_utc.csv"
MARKET_DATA_ACCOUNT = "market-data"
MARKET_DATA_SECRET = "kafka_market_data_password"
METRICS_URL = "http://strategy-execution:8080/metrics"
METRICS_TIMEOUT_S = 5.0
LOG_BRIDGE_TIMEOUT_S = 60.0
INCIDENT_TIMEOUT_S = 60.0
INCIDENT_POLL_S = 1.0
INCIDENT_MESSAGE = "version incident"
HELD_TIMEFRAME = "M5"
HELD_AFTER = timedelta(minutes=5)
# The minute of the held version in its M5 candle: not the first (the candle exists), not the last (closed).
HELD_MINUTE_OF_CANDLE = 2
M5_MINUTES = 5
# The deadline of a version is a fraction of the interval between the last two M1 versions (MS-33): the two
# minutes before the held one are published this far apart, so that the interval is known and short.
M1_INTERVAL_S = 1.0
INCIDENT_METRICS = {
    "missed": "market_structure_missed_versions_total",
    "late": "market_structure_late_versions_total",
    "recovered": "market_structure_recoveries_total",
}
LOOK_FIELDS = ("marker_symbol", "marker_position", "marker_color", "marker_group", "marker_text")
# The table of MS-43, by (row, side); a field that is absent here is not sent.
LEVEL_LOOK = {"marker_color": "#1E88E5", "marker_group": "levels.regular"}
LIQUIDITY_LOOK = {"marker_color": "#FB8C00", "marker_group": "levels.liquidity"}
HIGH_SHAPE = {"marker_symbol": "\u25bd", "marker_position": "above"}
LOW_SHAPE = {"marker_symbol": "\u25b3", "marker_position": "below"}
MARKER_ROWS = {
    ("level", "high"): {**HIGH_SHAPE, **LEVEL_LOOK},
    ("level", "low"): {**LOW_SHAPE, **LEVEL_LOOK},
    ("liquidity", "high"): {**HIGH_SHAPE, **LIQUIDITY_LOOK},
    ("liquidity", "low"): {**LOW_SHAPE, **LIQUIDITY_LOOK},
    ("trend", ""): {"marker_symbol": "\u25cf", "marker_color": "#FDD835", "marker_group": "trends"},
}
# The descriptions of the markers (MS-47): the kind of a `create` by its text.
MARKER_TEXTS = {
    "level": re.compile(r"^(?:H1|M5|M3) (high|low)(?: touched| crossed)?$"),
    "ext": re.compile(r"^(?:H1|M5|M3) ext liq$"),
    "int": re.compile(r"^(?:H1|M5|M3) int liq$"),
    "cand": re.compile(r"^(?:H1|M5|M3) candidate$"),
    "trend": re.compile(r"^(?:H1|M5|M3) trend (?:up|down)$"),
    "break": re.compile(r"^trend break (?:H1|M5|M3)$"),
}
# MS-44: the side of a liquidity marker by the trend at which it was placed.
LIQUIDITY_SIDES = {
    ("ext", "down"): "low",
    ("int", "down"): "high",
    ("cand", "down"): "high",
    ("ext", "up"): "high",
    ("int", "up"): "low",
    ("cand", "up"): "low",
}
# AC-I9-12: an hour of M1 minutes, one every MINUTE_PACE_S; the deadline is then about 0.33 s and the pause in
# the middle is thirty times as long.
PAUSE_END_AFTER = datetime.fromisoformat("2025-03-10T19:00:00+00:00")
MINUTE_PACE_S = 0.5
PAUSE_AFTER_MINUTES = 30
PAUSE_S = 10.0
HEALTH_PATH = "/health/"


class MarkerEventChecks:
    """What every event of the module must show, run by run."""

    def __init__(self, events: list[JsonObject], run_id: str, last_minute: datetime) -> None:
        """Check `events` of run `run_id`; no event may be later than `last_minute` (no look-ahead)."""
        self._events = events
        self._run_id = run_id
        self._last_minute = last_minute

    def assert_all(self) -> None:
        """Run every check."""
        self._sequence_and_identity()
        self._time_and_timeframe()
        self._marker_life()

    def timeframes(self) -> set[str]:
        """The timeframes the events relate to."""
        return {str(event["details"]["timeframe"]) for event in self._events}

    def _sequence_and_identity(self) -> None:
        assert [int(e["sequence"]) for e in self._events] == list(range(1, len(self._events) + 1)), "gaps"
        assert [str(e["event_id"]) for e in self._events] == [
            str(uuid.uuid5(uuid.UUID(self._run_id), str(e["sequence"]))) for e in self._events
        ], "event_id is not UUIDv5(run_id, sequence)"
        assert all(e["strategy_id"] == STRATEGY_ID for e in self._events), "an event of another strategy"
        assert all(e["details"]["instrument"] == INSTRUMENT for e in self._events), "another instrument"

    def _time_and_timeframe(self) -> None:
        for event in self._events:
            moment = parse_utc(str(event["event_time"]))
            assert moment.second == 0 and moment.microsecond == 0, f"event_time is not a minute: {event}"
            assert moment <= self._last_minute, f"an event looks ahead of the stream: {event}"
            timeframe = str(event["details"]["timeframe"])
            assert timeframe in MARKED_TIMEFRAMES, f"event timeframe {timeframe} is not H1, M5 or M3: {event}"
            assert str(event["type"]) == "MARKER", f"the module gives markers only: {event}"

    def _marker_life(self) -> None:
        created: dict[str, str] = {}
        hidden: set[str] = set()
        for event in self._events:
            details = event["details"]
            marker_id, action = details.get("marker_id"), details.get("marker_action")
            assert marker_id and action in MARKER_ACTIONS, f"marker fields missing or wrong: {event}"
            assert MARKER_ID_PATTERN.match(str(marker_id)), f"marker_id without its timeframe: {event}"
            assert str(marker_id).split(":")[0] == details["timeframe"], (
                f"marker of another timeframe: {event}"
            )
            if action == "create":
                created[str(marker_id)] = str(details["timeframe"])
                hidden.discard(str(marker_id))
                continue
            assert marker_id in created, f"{action} of a marker that was not created: {event}"
            assert marker_id not in hidden, f"{action} of a hidden marker: {event}"
            if action == "hide":
                hidden.add(str(marker_id))


class StructureRun(ExecutorRun):
    """A run of `market-structure`: its main timeframe is M1."""

    def start(self) -> None:
        """Send run.start with the timeframe M1."""
        self.sent_at = time.monotonic()
        self._management.start(self.run_id, STRATEGY_ID, INSTRUMENT, MAIN_TIMEFRAME)


@pytest.mark.kind("behaviour")
def test_AC_I7_08_market_structure_events_have_time_timeframe_and_marker_fields(
    management: ManagementPlayer, market: MarketPlayer, events: RunEventStream
) -> None:
    """A run of `market-structure` publishes valid marker events with the minute, the timeframe and the marker
    fields of the module; the warm-up shows the state of all three timeframes."""
    feed = market.feed
    start = feed.boundary_after(START_AFTER)
    end = feed.boundary_after(END_AFTER)
    last_minute = feed.last_m1_before(end)
    assert last_minute is not None and start < end
    market.replay_from(start)
    run = StructureRun(management, STRATEGY_ID, INSTRUMENT)
    run.start_running(RUNNING_WITHIN_S)
    try:
        warm_up = events.settled(run.run_id, 1, EVENTS_TIMEOUT_S)
        assert warm_up, "the warm-up showed no marker"
        assert all(e["details"]["marker_action"] == "create" for e in warm_up), (
            "the warm-up shows its state by create"
        )
        market.advance_to(end)
        published = events.settled(run.run_id, len(warm_up) + 1, EVENTS_TIMEOUT_S)
    finally:
        run.stop(STOPPED_WITHIN_S)
    checks = MarkerEventChecks(published, run.run_id, last_minute)
    checks.assert_all()
    assert checks.timeframes() == MARKED_TIMEFRAMES, f"timeframes seen: {sorted(checks.timeframes())}"
    assert len(published) > len(warm_up), "the live part of the run changed no marker"
    assert timedelta(0) < last_minute - parse_utc(str(warm_up[0]["event_time"])), (
        "the warm-up shows no history"
    )


class HoldingFeed(CandleFeed):
    """The oracle's stream from which single messages can be held back and published later."""

    def publish_positions(self, positions: Sequence[int], next_index: int) -> None:
        """Publish exactly the messages at `positions`; the feed then continues at `next_index`."""
        self._publisher.publish_all(CANDLES_TOPIC, [self._record(position) for position in positions])
        self._position = next_index


class HeldVersion:
    """One M5 version to hold back: where its M1 group starts and ends in the stream."""

    def __init__(self, messages: Sequence[OracleMessage], after: datetime) -> None:
        """Choose the first suitable M1 minute later than `after`.

        Its close differs from the closes of the earlier minutes of its M5 candle, so the version held back
        fits no other expected version (the module matches by candle, close and range).
        """
        starts = [index for index, message in enumerate(messages) if message.candle.timeframe == M1]
        for place in range(HELD_MINUTE_OF_CANDLE, len(starts) - 1):
            group = [messages[i].candle for i in starts[place - HELD_MINUTE_OF_CANDLE : place + 1]]
            moment = group[-1].open_time
            if moment <= after or moment.minute % M5_MINUTES != HELD_MINUTE_OF_CANDLE:
                continue
            if group[-1].open_time - group[0].open_time != timedelta(minutes=HELD_MINUTE_OF_CANDLE):
                continue
            if group[-1].close in (candle.close for candle in group[:-1]):
                continue
            self.minute = moment
            self.earlier_start = starts[place - 1]
            self.start, self.end = starts[place], starts[place + 1]
            self.position = next(
                i for i in range(self.start, self.end) if messages[i].candle.timeframe == HELD_TIMEFRAME
            )
            return
        raise AssertionError(f"the data has no suitable {HELD_TIMEFRAME} version after {after}")

    def others(self) -> list[int]:
        """The positions of the M1 group without the held version."""
        return [index for index in range(self.start, self.end) if index != self.position]


class IncidentMetrics:
    """The version incident counters of strategy-execution's /metrics, by (kind, timeframe)."""

    def read(self) -> dict[tuple[str, str], int]:
        """Every sample of the three counters; a counter or a marked timeframe that is absent fails."""
        response = httpx.get(METRICS_URL, timeout=METRICS_TIMEOUT_S)
        assert response.status_code == 200, f"/metrics answered {response.status_code}"
        samples: dict[tuple[str, str], int] = {}
        for kind, name in INCIDENT_METRICS.items():
            pattern = re.compile(rf'^{name}\{{timeframe="([^"]+)"\}} (\S+)$', re.MULTILINE)
            for timeframe, value in pattern.findall(response.text):
                samples[(kind, timeframe)] = int(float(value))
            absent = sorted(t for t in MARKED_TIMEFRAMES if (kind, t) not in samples)
            assert not absent, f"/metrics has no {name} for {absent}"
        return samples


class IncidentLog:
    """The `version incident` lines of one run in the log of strategy-execution."""

    def __init__(self, text: str, run_id: str) -> None:
        """Read the JSON lines of `text` (each may carry the prefix of Compose)."""
        records = [self._record(line) for line in text.splitlines()]
        self._lines = [
            record
            for record in records
            if record.get("message") == INCIDENT_MESSAGE and record.get("run_id") == run_id
        ]

    def counts(self) -> Counter[tuple[str, str]]:
        """Lines by (kind, timeframe)."""
        return Counter((str(line["kind"]), str(line["timeframe"])) for line in self._lines)

    def kinds_of(self, timeframe: str, minute: datetime) -> set[str]:
        """The kinds logged for the expected version of `minute`."""
        return {
            str(line["kind"])
            for line in self._lines
            if line["timeframe"] == timeframe and parse_utc(str(line["minute"])) == minute
        }

    def levels(self) -> set[str]:
        """The levels of the lines."""
        return {str(line["level"]) for line in self._lines}

    @staticmethod
    def _record(line: str) -> JsonObject:
        start = line.find("{")
        if start < 0:
            return {}
        try:
            decoded = json.loads(line[start:])
        except json.JSONDecodeError:
            return {}
        return decoded if isinstance(decoded, dict) else {}


@pytest.fixture
def holding_feed(
    set_settings: SetSettings, secret_files: SecretFiles, validator: ContractValidator
) -> HoldingFeed:
    """The oracle's stream with M3, as the session's feed, with its own position and sequences."""
    credentials = KafkaCredentials(MARKET_DATA_ACCOUNT, secret_files.read(MARKET_DATA_SECRET))
    rows = CsvFixture(set_settings.fixture_dir / FIXTURE).rows
    publisher = KafkaPublisher(set_settings.kafka_bootstrap, credentials)
    messages = StreamOracle(rows, AGGREGATED_WITH_M3).messages
    return HoldingFeed(publisher, validator, INSTRUMENT, messages)


@pytest.mark.kind("behaviour")
def test_AC_I8_13_version_incidents_are_counted_in_metrics_and_log(
    management: ManagementPlayer,
    stubs: dict[str, StubClient],
    holding_feed: HoldingFeed,
    events: RunEventStream,
    bridge: HostBridge,
    host_facts: HostFacts,
) -> None:
    """An M5 version published after its deadline is counted as missed, recovered and late; the counters of
    `/metrics` grow by exactly the run's `version incident` log lines, by kind and timeframe."""
    market = MarketPlayer(stubs["market-data"], holding_feed, INSTRUMENT)
    start = holding_feed.boundary_after(START_AFTER)
    held = HeldVersion(holding_feed.messages, START_AFTER + HELD_AFTER)
    market.replay_from(start)
    metrics = IncidentMetrics()
    before = metrics.read()
    run = StructureRun(management, STRATEGY_ID, INSTRUMENT)
    run.start_running(RUNNING_WITHIN_S)
    try:
        assert events.settled(run.run_id, 1, EVENTS_TIMEOUT_S), "the warm-up showed no marker"
        market.advance_to(held.earlier_start)
        time.sleep(M1_INTERVAL_S)
        market.advance_to(held.start)
        time.sleep(M1_INTERVAL_S)
        holding_feed.publish_positions(held.others(), held.end)
        missed = ("missed", HELD_TIMEFRAME)
        Poller(INCIDENT_POLL_S).until_true(
            lambda: metrics.read()[missed] > before[missed],
            INCIDENT_TIMEOUT_S,
            f"a missed {HELD_TIMEFRAME} version in /metrics",
        )
        late = ("late", HELD_TIMEFRAME)
        late_before = metrics.read()[late]
        holding_feed.publish_positions([held.position], held.end)
        Poller(INCIDENT_POLL_S).until_true(
            lambda: metrics.read()[late] > late_before,
            INCIDENT_TIMEOUT_S,
            f"a late {HELD_TIMEFRAME} version in /metrics",
        )
    finally:
        run.stop(STOPPED_WITHIN_S)
    after = metrics.read()
    bridge.perform("executor-logs", LOG_BRIDGE_TIMEOUT_S, {"FACT": "ac-i8-13"})
    log = IncidentLog(host_facts.text("ac-i8-13.log"), run.run_id)
    assert log.kinds_of(HELD_TIMEFRAME, held.minute) == set(INCIDENT_METRICS), (
        f"the held version of {held.minute} is logged as {log.kinds_of(HELD_TIMEFRAME, held.minute)}"
    )
    assert log.levels() == {"info"}, f"levels of the incident lines: {log.levels()}"
    grown = Counter({key: after[key] - before[key] for key in after if after[key] != before[key]})
    assert grown == log.counts(), f"/metrics grew by {dict(grown)}, the log has {dict(log.counts())}"


class MarkerLookChecks:
    """The presentation fields of the events of one run (MS-43 .. MS-45)."""

    def __init__(self, events: list[JsonObject]) -> None:
        """Check `events`."""
        self._events = events
        self.kinds: set[str] = set()
        self.rows: set[tuple[str, str]] = set()

    def assert_all(self) -> None:
        """A `create` has exactly the fields of its row; an `update` and a `hide` have none."""
        for event in self._events:
            details = event["details"]
            sent = {name: details[name] for name in LOOK_FIELDS if name in details}
            if details["marker_action"] != "create":
                assert not sent, f"{details['marker_action']} carries {sent}: {event}"
                continue
            kind, row = self._row_of(event)
            assert sent == MARKER_ROWS[row], f"the {kind} of the row {row} carries {sent}: {event}"
            self.kinds.add(kind)
            self.rows.add(row)

    @staticmethod
    def _row_of(event: JsonObject) -> tuple[str, tuple[str, str]]:
        text = str(event["content"]["text"])
        kinds = [kind for kind, pattern in MARKER_TEXTS.items() if pattern.match(text)]
        assert len(kinds) == 1, f"the description names no marker of MS-43: {event}"
        kind = kinds[0]
        if kind == "level":
            return kind, (kind, MARKER_TEXTS[kind].sub(r"\1", text))
        if kind in ("trend", "break"):
            return kind, ("trend", "")
        trend = str(event["details"]["marker_id"]).rsplit(":", 1)[-1]
        assert (kind, trend) in LIQUIDITY_SIDES, f"marker_id does not end with the trend: {event}"
        return kind, ("liquidity", LIQUIDITY_SIDES[(kind, trend)])


@pytest.mark.kind("behaviour")
def test_AC_I9_10_every_created_marker_has_the_fields_of_its_row(
    management: ManagementPlayer, market: MarketPlayer, events: RunEventStream
) -> None:
    """Over a warm-up and four live hours every row of the table is created at both sides with its symbol,
    position, colour and group, without `marker_text`; no `update` and no `hide` changes the look."""
    feed = market.feed
    start = feed.boundary_after(START_AFTER)
    end = feed.boundary_after(END_AFTER)
    market.replay_from(start)
    run = StructureRun(management, STRATEGY_ID, INSTRUMENT)
    run.start_running(RUNNING_WITHIN_S)
    try:
        warm_up = events.settled(run.run_id, 1, EVENTS_TIMEOUT_S)
        assert warm_up, "the warm-up showed no marker"
        market.advance_to(end)
        published = events.settled(run.run_id, len(warm_up) + 1, EVENTS_TIMEOUT_S)
    finally:
        run.stop(STOPPED_WITHIN_S)
    checks = MarkerLookChecks(published)
    checks.assert_all()
    assert checks.kinds == set(MARKER_TEXTS), f"kinds of markers created: {sorted(checks.kinds)}"
    assert checks.rows == set(MARKER_ROWS), f"rows of the table created: {sorted(checks.rows)}"
    actions = {str(event["details"]["marker_action"]) for event in published}
    assert actions == MARKER_ACTIONS, f"actions seen: {sorted(actions)}"


class PacedReplay:
    """A run of `market-structure` fed one M1 minute with its aggregates at a time, at a steady pace."""

    def __init__(
        self,
        management: ManagementPlayer,
        market: MarketPlayer,
        stub: StubClient,
        events: RunEventStream,
    ) -> None:
        """Play through `market`; `stub` is the market-data stub that records the history requests."""
        self._management = management
        self._market = market
        self._stub = stub
        self._events = events

    def play(self, pause_s: float) -> list[JsonObject]:
        """Play the window with a silence of `pause_s` in the middle; return the events without their ids.

        Fails when the history is asked after the warm-up, when the run does not stay `running`, or when a
        counter of missed, late or recovered versions grows.
        """
        feed = self._market.feed
        start = feed.boundary_after(START_AFTER)
        end = feed.boundary_after(PAUSE_END_AFTER)
        minutes = [
            index
            for index, message in enumerate(feed.messages)
            if start < index <= end and message.candle.timeframe == M1
        ]
        self._market.replay_from(start)
        metrics = IncidentMetrics()
        before = metrics.read()
        run = StructureRun(self._management, STRATEGY_ID, INSTRUMENT)
        run.start_running(RUNNING_WITHIN_S)
        try:
            warm_up = self._events.settled(run.run_id, 1, EVENTS_TIMEOUT_S)
            assert warm_up, "the warm-up showed no marker"
            assert self._history_requests(0), "the stub recorded no history request of the warm-up"
            requests = self._stub.request_count()
            before_pause = 0
            for number, boundary in enumerate(minutes, start=1):
                self._market.advance_to(boundary)
                time.sleep(MINUTE_PACE_S)
                if number == PAUSE_AFTER_MINUTES:
                    before_pause = len(self._events.of(run.run_id))
                    time.sleep(pause_s)
            published = self._events.settled(run.run_id, len(warm_up) + 1, EVENTS_TIMEOUT_S)
            asked = self._history_requests(requests)
            assert not asked, f"the history was asked: {asked}"
            states = [status.state for status in self._management.of_run(run.run_id)]
            assert states == ["running"], f"states of the run: {states}"
        finally:
            run.stop(STOPPED_WITHIN_S)
        assert len(warm_up) < before_pause < len(published), "no marker before or after the pause"
        after = metrics.read()
        assert after == before, f"version incidents grew from {before} to {after}"
        MarkerLookChecks(published).assert_all()
        return [
            {name: value for name, value in event.items() if name not in ("event_id", "run_id")}
            for event in published
        ]

    def _history_requests(self, since: int) -> list[JsonObject]:
        """The requests the market-data stub recorded after `since`, without the health probes of Compose."""
        return [
            request
            for request in self._stub.requests(since)
            if not str(request["path"]).startswith(HEALTH_PATH)
        ]


@pytest.mark.kind("behaviour")
def test_AC_I9_12_a_pause_longer_than_any_deadline_changes_nothing(
    management: ManagementPlayer,
    market: MarketPlayer,
    stubs: dict[str, StubClient],
    events: RunEventStream,
) -> None:
    """The same candles with and without a silence in the middle give the same events; no version is missed,
    late or recovered, the history is not asked and the run stays `running`."""
    replay = PacedReplay(management, market, stubs["market-data"], events)

    steady = replay.play(0.0)
    paused = replay.play(PAUSE_S)

    assert paused == steady, f"{len(steady)} events without the pause, {len(paused)} with it"
