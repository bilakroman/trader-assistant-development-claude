"""Check of the gateway set for the events of every timeframe of iteration 7: AC-I7-12.

Written from acceptance-i7.md (AC-I7-12) and ws-protocol.md (contract set 1.4.0: a `strategy_events`
subscription matches the events of its instrument, whatever `details.timeframe` they carry). The events are
published to strategy.events.v1 with the account of strategy-execution; each is validated against the 1.4.0
schema before it is published. Runs before test_d_upstream.py, which changes the gateway's configuration.
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime

import pytest

from acceptance.collector import FrameCollector
from acceptance.contracts import ContractValidator
from acceptance.eventfeed import ExecutorPlayer
from acceptance.gatewayset import Payloads, Subscribers
from acceptance.jsontypes import JsonObject
from acceptance.oracleevents import EVENT_MESSAGE_TYPE, OracleRunEvents
from acceptance.rest import GatewayApi

WEBSOCKET_URL = "ws://gateway:8080/ws"
INSTRUMENT = "EURUSD"
OTHER_INSTRUMENT = "GBPUSD"
SUBSCRIBED_TIMEFRAME = "M1"
EVENT_TIMEFRAMES = ("M1", "M3", "M5", "H1")
STRATEGY = "market-structure"
EVENT_TIME = datetime(2025, 3, 10, 10, 0, tzinfo=UTC)
RELAY_TIMEOUT_S = 60.0
QUIET_S = 3.0


class MarkerEvents:
    """Strategy events of one run, as messages of strategy.events.v1, one per requested timeframe."""

    def __init__(self, run_id: str) -> None:
        """The events belong to run_id; sequences start at 1 and have no gaps."""
        self._run_id = run_id
        self._published = 0

    def message(self, instrument: str, timeframe: str) -> JsonObject:
        """The next event of the run, for instrument and `details.timeframe`."""
        self._published += 1
        payload: JsonObject = {
            "event_id": OracleRunEvents.event_id(self._run_id, self._published),
            "run_id": self._run_id,
            "strategy_id": STRATEGY,
            "sequence": self._published,
            "event_time": EVENT_TIME.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "type": "MARKER",
            "content": {"text": f"{instrument} {timeframe}"},
            "details": {
                "instrument": instrument,
                "timeframe": timeframe,
                "marker_id": f"{instrument}-{timeframe}",
                "marker_action": "create",
            },
        }
        message = OracleRunEvents.message_of(payload)
        assert message["type"] == EVENT_MESSAGE_TYPE
        return message


@pytest.mark.kind("behaviour")
def test_AC_I7_12_events_of_every_timeframe_reach_the_subscription_of_their_instrument(
    validator: ContractValidator, api: GatewayApi, event_producer: ExecutorPlayer
) -> None:
    """Subscription (EURUSD, M1): EURUSD events of M1, M3, M5, H1 arrive unchanged, the GBPUSD one not."""
    events = MarkerEvents(str(uuid.uuid4()))
    collector = FrameCollector(
        WEBSOCKET_URL,
        validator,
        str(api.cookie),
        [("strategy_events", INSTRUMENT, SUBSCRIBED_TIMEFRAME)],
        "ws:ac-i7-12",
    )
    waiting = Subscribers(RELAY_TIMEOUT_S)
    expected: list[JsonObject] = []
    with collector:
        waiting.subscribed(collector, 1, "the strategy_events subscription")
        for timeframe in EVENT_TIMEFRAMES:
            message = events.message(INSTRUMENT, timeframe)
            event_producer.publish(message)
            expected.append(message["payload"])
        event_producer.publish(events.message(OTHER_INSTRUMENT, SUBSCRIBED_TIMEFRAME))
        waiting.payloads(
            collector, "strategy_event", len(expected), f"{INSTRUMENT} events of every timeframe"
        )
        time.sleep(QUIET_S)
        relayed = Payloads.of(collector.frames(), "strategy_event")
    assert relayed == expected, (
        f"{len(relayed)} events relayed ({[e['details']['timeframe'] for e in relayed]}), "
        f"{len(expected)} expected, or not equal; an event of {OTHER_INSTRUMENT} must not arrive"
    )
