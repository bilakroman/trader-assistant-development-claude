"""Checks of the gateway set: /ws frames and the relay of candles, events and runs from Kafka.

The checks publish to the topics the gateway consumes with the producers' accounts and compare the frames the
gateway sends with the messages on the topic (ws-protocol.md: every candle version, every event, every run
state change of the subscription, nothing else; contracts/streams.md: a run message whose state_version is not
higher is dropped). Moved parts:
- NC-I1-04, NC-I2-08 (the same check in iterations 1 and 2, implemented once with the condition of both):
  invalid frames are answered with an `error` frame and the connection stays open; a valid subscription
  afterwards is answered `subscribed` (old test: checks/test_i2_access.py::test_NC_I2_08, same frames).
- AC-I3-13, gateway part: for M1, M5, M15 and H1 the REST candles through the gateway equal market-data's
  answer (query parameters forwarded) and a `candles` subscription receives exactly the published versions of
  its instrument and timeframe in order (design-i3.md: H1 through the contract enum); the page part is in the
  web set.
- AC-I3-11, gateway part: the events of each demo strategy (every type) published to strategy.events.v1 reach
  the `strategy_events` subscription of their instrument and timeframe unchanged and in order, and no other;
  the stored events of each run read through the gateway equal strategy-outcomes' pages; the markers stay in
  the web set and the replay run in the system set.
- AC-I3-09, gateway part: after a rewind of the stream the earlier candles are relayed as published (the page
  needs them to start its full load), and the run's `failed` `data_rewound` reaches the `runs` subscription;
  an older run version is not relayed. The run part is in strategy-execution, the page's full load in web.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Iterator
from datetime import timedelta

import pytest

from acceptance.candlefeed import CandleFeed
from acceptance.collector import FrameCollector
from acceptance.contracts import ContractKind, ContractValidator
from acceptance.eventfeed import ExecutorPlayer, StoredEventReader
from acceptance.gatewayset import InvalidFrameProbe, Payloads, RunMessages, RunPublisher, Subscribers
from acceptance.jsontypes import JsonObject
from acceptance.kafka import TopicTap, ValidatedView
from acceptance.oracle import STRATEGY_IDS, OracleMessage
from acceptance.oracleevents import OracleRunEvents
from acceptance.rest import GatewayApi
from acceptance.setconfig import SetSettings
from acceptance.stubclient import StubClient
from acceptance.websocket import WebSocketSession

WEBSOCKET_URL = "ws://gateway:8080/ws"
INSTRUMENT = "EURUSD"
OTHER_INSTRUMENT = "GBPUSD"
TIMEFRAMES = ("M1", "M5", "M15", "H1")
EVENT_TIMEFRAME = "M5"
OTHER_EVENT_TIMEFRAME = "M15"
EVENT_TYPES = {"BUY", "SELL", "MESSAGE", "MARKER"}
CANDLES_TOPIC = "market.candles.v1"
CANDLES_PATH = "/api/v1/candles"
FRAME_TIMEOUT_S = 5.0
RELAY_TIMEOUT_S = 60.0
QUIET_S = 3.0
RELAYED_MINUTES = 70
REWIND_FIRST_MINUTES = 30
REWIND_AGAIN_MINUTES = 5
EVENT_PAGE_LIMIT = 7
REST_WINDOW = {"from": "2025-03-10T00:00:00Z", "to": "2025-03-10T12:00:00Z", "limit": "20"}


@pytest.fixture
def candle_tap(set_settings: SetSettings, validator: ContractValidator) -> Iterator[ValidatedView]:
    """market.candles.v1 from now on, validated: what the gateway must relay."""
    tap = TopicTap(set_settings.kafka_bootstrap, CANDLES_TOPIC, from_beginning=False)
    tap.start()
    yield ValidatedView(tap, ContractKind.CANDLE_MESSAGE, validator)
    tap.stop()


@pytest.mark.kind("behaviour")
def test_NC_I1_04_invalid_frame_is_answered_with_an_error_and_the_connection_stays_open(
    validator: ContractValidator, api: GatewayApi
) -> None:
    """Each invalid frame is answered with an error frame; the connection stays open."""
    with WebSocketSession(WEBSOCKET_URL, validator, "ws:nc-i1-04", cookie=api.cookie) as socket:
        probe = InvalidFrameProbe(socket, FRAME_TIMEOUT_S)
        for text, answer in probe.answers():
            assert answer == "error", f"{text!r} was answered with {answer}"
        assert socket.is_alive(), "the connection did not stay open"


@pytest.mark.kind("behaviour")
def test_NC_I2_08_invalid_frames_error_and_a_valid_subscription_follows(
    validator: ContractValidator, api: GatewayApi
) -> None:
    """Invalid frames are answered with error frames, the connection stays open and still subscribes."""
    with WebSocketSession(WEBSOCKET_URL, validator, "ws:nc-i2-08", cookie=api.cookie) as socket:
        probe = InvalidFrameProbe(socket, FRAME_TIMEOUT_S)
        for text, answer in probe.answers():
            assert answer == "error", f"{text!r} was answered with {answer}"
        assert socket.is_alive(), "the connection did not stay open"
        socket.subscribe("candles", INSTRUMENT, "M1")
        subscribed = probe.next_frame("the subscribed frame")
        assert subscribed.type == "subscribed", subscribed.message


@pytest.mark.kind("behaviour")
def test_AC_I3_13_candles_of_every_timeframe_through_rest_and_ws(
    validator: ContractValidator,
    api: GatewayApi,
    market_data_direct: GatewayApi,
    stubs: dict[str, StubClient],
    candle_feed: CandleFeed,
    candle_tap: ValidatedView,
) -> None:
    """M1, M5, M15, H1: REST equals market-data's; each subscription gets exactly its published versions."""
    market_data = stubs["market-data"]
    for timeframe in TIMEFRAMES:
        for extra in ({}, REST_WINDOW):
            params = {"instrument": INSTRUMENT, "timeframe": timeframe, **extra}
            mark = market_data.request_count()
            answer = api.call("GET", CANDLES_PATH, params=params)
            assert answer.status_code == 200, f"{params}: {answer.body}"
            forwarded = [r for r in market_data.requests(mark) if r["operation"] == "listCandles"]
            assert len(forwarded) == 1, f"{params}: {len(forwarded)} requests forwarded"
            sent = {key: [value] for key, value in params.items()}
            assert forwarded[0]["query"] == sent, f"{params}: forwarded {forwarded[0]['query']}"
            direct = market_data_direct.call("GET", CANDLES_PATH, params=params)
            assert answer.body == direct.body, f"{params}: the gateway changed market-data's answer"
            assert answer.items, f"{params}: no candles"
    keys = [(INSTRUMENT, timeframe) for timeframe in TIMEFRAMES] + [(OTHER_INSTRUMENT, "M1")]
    collectors = {
        key: FrameCollector(
            WEBSOCKET_URL, validator, str(api.cookie), [("candles", key[0], key[1])], f"ws:ac-i3-13-{key[1]}"
        )
        for key in keys
    }
    waiting = Subscribers(RELAY_TIMEOUT_S)
    for collector in collectors.values():
        collector.__enter__()
    try:
        for key, collector in collectors.items():
            waiting.subscribed(collector, 1, f"{key}")
        first = candle_feed.messages[0].candle.open_time
        end = candle_feed.boundary_after(first + timedelta(minutes=RELAYED_MINUTES))
        count = candle_feed.publish_until(end)
        published = waiting.collected(
            lambda: [message.payload for message in candle_tap.refresh()], count, "the published candles"
        )
        expected = {
            key: [p for p in published if (p["instrument"], p["timeframe"]) == key] for key in collectors
        }
        for (instrument, timeframe), collector in collectors.items():
            if instrument == INSTRUMENT:
                assert expected[(instrument, timeframe)], f"nothing was published for {timeframe}"
            waiting.payloads(
                collector, "candle", len(expected[(instrument, timeframe)]), f"{instrument} {timeframe}"
            )
        time.sleep(QUIET_S)
        for (instrument, timeframe), collector in collectors.items():
            relayed = Payloads.of(collector.frames(), "candle")
            assert relayed == expected[(instrument, timeframe)], (
                f"{instrument} {timeframe}: {len(relayed)} relayed, "
                f"{len(expected[(instrument, timeframe)])} published, or not equal"
            )
    finally:
        for collector in collectors.values():
            collector.__exit__(None, None, None)


@pytest.mark.kind("behaviour")
def test_AC_I3_11_events_of_every_type_are_relayed_and_proxied(
    validator: ContractValidator,
    api: GatewayApi,
    outcomes_direct: GatewayApi,
    stubs: dict[str, StubClient],
    event_producer: ExecutorPlayer,
    oracle_messages: list[OracleMessage],
) -> None:
    """Each demo strategy's events reach their subscription unchanged and in order; REST pages are relayed."""
    subscriptions = {
        "main": (INSTRUMENT, EVENT_TIMEFRAME),
        "other timeframe": (INSTRUMENT, OTHER_EVENT_TIMEFRAME),
        "other instrument": (OTHER_INSTRUMENT, EVENT_TIMEFRAME),
    }
    collectors = {
        name: FrameCollector(
            WEBSOCKET_URL,
            validator,
            str(api.cookie),
            [("strategy_events", key[0], key[1])],
            f"ws:ac-i3-11-{name}",
        )
        for name, key in subscriptions.items()
    }
    waiting = Subscribers(RELAY_TIMEOUT_S)
    published: list[JsonObject] = []
    runs: list[tuple[str, str]] = []
    for collector in collectors.values():
        collector.__enter__()
    try:
        for name, collector in collectors.items():
            waiting.subscribed(collector, 1, name)
        for strategy in STRATEGY_IDS:
            run_id = str(uuid.uuid4())
            runs.append((strategy, run_id))
            for message in OracleRunEvents(strategy, INSTRUMENT, oracle_messages).messages(run_id):
                event_producer.publish(message)
                published.append(message["payload"])
        waiting.payloads(collectors["main"], "strategy_event", len(published), "the main subscription")
        time.sleep(QUIET_S)
        relayed = Payloads.of(collectors["main"].frames(), "strategy_event")
        assert relayed == published, (
            f"{len(relayed)} events relayed, {len(published)} published, or not equal"
        )
        assert {str(event["type"]) for event in relayed} >= EVENT_TYPES, "not every event type was relayed"
        waiting.payloads(
            collectors["other timeframe"], "strategy_event", len(published), "the other timeframe"
        )
        same_instrument = Payloads.of(collectors["other timeframe"].frames(), "strategy_event")
        assert same_instrument == published, (
            "contract 1.4.0: events go to every timeframe of their instrument"
        )
        stray = Payloads.of(collectors["other instrument"].frames(), "strategy_event")
        assert not stray, f"{len(stray)} events relayed to the subscription of another instrument"
    finally:
        for collector in collectors.values():
            collector.__exit__(None, None, None)
    outcomes = stubs["strategy-outcomes"]
    through_gateway = StoredEventReader(api, EVENT_PAGE_LIMIT)
    direct = StoredEventReader(outcomes_direct, EVENT_PAGE_LIMIT)
    for strategy, run_id in runs:
        stored = outcomes.control("run-events", run_id, {"strategy_id": strategy})
        events = through_gateway.events(run_id)
        assert len(events) == int(stored["stored"]), f"{strategy}: {len(events)} of {stored['stored']} events"
        assert events == direct.events(run_id), f"{strategy}: the gateway changed strategy-outcomes' pages"


@pytest.mark.kind("behaviour")
def test_AC_I3_09_rewound_candles_and_data_rewound_run_are_relayed(
    validator: ContractValidator,
    api: GatewayApi,
    candle_feed: CandleFeed,
    candle_tap: ValidatedView,
    run_producer: RunPublisher,
) -> None:
    """A rewound stream is relayed as published; failed data_rewound reaches `runs`, an old version not."""
    waiting = Subscribers(RELAY_TIMEOUT_S)
    collector = FrameCollector(
        WEBSOCKET_URL,
        validator,
        str(api.cookie),
        [("candles", INSTRUMENT, "M1"), ("runs", None, None)],
        "ws:ac-i3-09",
    )
    with collector:
        waiting.subscribed(collector, 2, "candles M1 and runs")
        run = RunMessages("every-fifth-candle", INSTRUMENT, EVENT_TIMEFRAME)
        changes = [run.change("starting"), run.change("running")]
        for message in changes:
            run_producer.publish(message)
        first = candle_feed.messages[0].candle.open_time
        count = candle_feed.publish_until(
            candle_feed.boundary_after(first + timedelta(minutes=REWIND_FIRST_MINUTES))
        )
        candle_feed.seek(0)
        count += candle_feed.publish_until(
            candle_feed.boundary_after(first + timedelta(minutes=REWIND_AGAIN_MINUTES))
        )
        failed = run.change("failed", "data_rewound")
        run_producer.publish(failed)
        run_producer.publish(changes[1])
        later = RunMessages("every-fifth-candle", INSTRUMENT, EVENT_TIMEFRAME)
        marker = later.change("starting")
        run_producer.publish(marker)
        everything = waiting.collected(
            lambda: [message.payload for message in candle_tap.refresh()], count, "the published candles"
        )
        published = [payload for payload in everything if payload["timeframe"] == "M1"]
        relayed_runs = waiting.payloads(collector, "run", 4, "the run messages up to the next run")
        assert relayed_runs == [m["payload"] for m in (*changes, failed, marker)], (
            f"run frames: {[(r['run_id'][:8], r['state'], r['state_version']) for r in relayed_runs]}"
        )
        waiting.payloads(collector, "candle", len(published), "the M1 candles")
        time.sleep(QUIET_S)
        relayed = Payloads.of(collector.frames(), "candle")
        assert relayed == published, (
            f"{len(relayed)} M1 candles relayed, {len(published)} published, or not equal"
        )
        times = [str(candle["open_time"]) for candle in relayed]
        assert any(later_time < earlier for earlier, later_time in zip(times, times[1:], strict=False)), (
            "the rewind (an earlier open_time) was not relayed"
        )
