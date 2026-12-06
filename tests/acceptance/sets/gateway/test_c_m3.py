"""Checks of the gateway set for the timeframe M3 of iteration 4: AC-I4-10.

Written from acceptance-i4.md, design-i4.md ("M3 timeframe", gateway: REST candles and WebSocket subscriptions
accept M3 through the contract enum), ws-protocol.md (subscriptions, invalid frames) and the contracts of set
1.3.0. The market-data stub serves the oracle's M3 candles of the EURUSD fixture; the M3 messages are
published to market.candles.v1 by the check with the account of market-data. Runs before test_d_upstream.py,
which changes the gateway's configuration.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from datetime import timedelta

import pytest

from acceptance.candlefeed import CandleFeed
from acceptance.collector import FrameCollector
from acceptance.contracts import ContractKind, ContractValidator
from acceptance.gatewayset import InvalidFrameProbe, Payloads, Subscribers
from acceptance.kafka import TopicTap, ValidatedView
from acceptance.rest import GatewayApi
from acceptance.setconfig import SetSettings
from acceptance.stubclient import StubClient
from acceptance.websocket import WebSocketSession

WEBSOCKET_URL = "ws://gateway:8080/ws"
INSTRUMENT = "EURUSD"
M3 = "M3"
UNKNOWN_TIMEFRAME = "M2"
CANDLES_TOPIC = "market.candles.v1"
CANDLES_PATH = "/api/v1/candles"
FRAME_TIMEOUT_S = 5.0
RELAY_TIMEOUT_S = 60.0
QUIET_S = 3.0
RELAYED_MINUTES = 70
REST_WINDOW = {"from": "2025-03-10T00:00:00Z", "to": "2025-03-10T12:00:00Z", "limit": "20"}


@pytest.fixture
def candle_tap(set_settings: SetSettings, validator: ContractValidator) -> Iterator[ValidatedView]:
    """market.candles.v1 from now on, validated: what the gateway must relay."""
    tap = TopicTap(set_settings.kafka_bootstrap, CANDLES_TOPIC, from_beginning=False)
    tap.start()
    yield ValidatedView(tap, ContractKind.CANDLE_MESSAGE, validator)
    tap.stop()


@pytest.mark.kind("behaviour")
def test_AC_I4_10_rest_candles_of_m3(
    api: GatewayApi, market_data_direct: GatewayApi, stubs: dict[str, StubClient]
) -> None:
    """GET candles of M3: 200 with the stub's M3 candles (validated), forwarded once, unchanged."""
    market_data = stubs["market-data"]
    for extra in ({}, REST_WINDOW):
        params = {"instrument": INSTRUMENT, "timeframe": M3, **extra}
        mark = market_data.request_count()
        answer = api.call("GET", CANDLES_PATH, params=params)
        assert answer.status_code == 200, f"{params}: {answer.status_code} {answer.body}"
        forwarded = [r for r in market_data.requests(mark) if r["operation"] == "listCandles"]
        assert len(forwarded) == 1, f"{params}: {len(forwarded)} requests forwarded"
        sent = {key: [value] for key, value in params.items()}
        assert forwarded[0]["query"] == sent, f"{params}: forwarded {forwarded[0]['query']}"
        direct = market_data_direct.call("GET", CANDLES_PATH, params=params)
        assert direct.status_code == 200 and direct.items, f"{params}: the stub serves no M3 candle"
        assert answer.body == direct.body, f"{params}: the gateway changed market-data's answer"
        assert {item["timeframe"] for item in answer.items} == {M3}, f"{params}: not only M3 candles"


@pytest.mark.kind("behaviour")
def test_AC_I4_10_m3_subscription_receives_the_published_versions(
    validator: ContractValidator, api: GatewayApi, m3_candle_feed: CandleFeed, candle_tap: ValidatedView
) -> None:
    """A `candles` subscription on M3 is accepted and receives exactly the published M3 versions in order."""
    collector = FrameCollector(
        WEBSOCKET_URL, validator, str(api.cookie), [("candles", INSTRUMENT, M3)], "ws:ac-i4-10-M3"
    )
    waiting = Subscribers(RELAY_TIMEOUT_S)
    with collector:
        waiting.subscribed(collector, 1, "the M3 subscription")
        first = m3_candle_feed.messages[0].candle.open_time
        end = m3_candle_feed.boundary_after(first + timedelta(minutes=RELAYED_MINUTES))
        count = m3_candle_feed.publish_until(end)
        published = waiting.collected(
            lambda: [message.payload for message in candle_tap.refresh()], count, "the published candles"
        )
        expected = [p for p in published if (p["instrument"], p["timeframe"]) == (INSTRUMENT, M3)]
        assert expected, "nothing was published for M3"
        waiting.payloads(collector, "candle", len(expected), f"{INSTRUMENT} {M3}")
        time.sleep(QUIET_S)
        relayed = Payloads.of(collector.frames(), "candle")
    assert relayed == expected, (
        f"{INSTRUMENT} {M3}: {len(relayed)} relayed, {len(expected)} published, or not equal"
    )


@pytest.mark.kind("behaviour")
def test_AC_I4_10_unknown_timeframe_m2_is_still_rejected(
    validator: ContractValidator, api: GatewayApi
) -> None:
    """A subscription on M2 is answered with an `error` frame, not subscribed; the connection stays open."""
    with WebSocketSession(WEBSOCKET_URL, validator, "ws:ac-i4-10-M2", cookie=api.cookie) as socket:
        probe = InvalidFrameProbe(socket, FRAME_TIMEOUT_S)
        subscription = {"channel": "candles", "instrument": INSTRUMENT, "timeframe": UNKNOWN_TIMEFRAME}
        socket.send_unvalidated(json.dumps({"action": "subscribe", "subscription": subscription}))
        answer = probe.next_frame("the answer to a subscription on M2")
        assert answer.type == "error", f"a subscription on M2 was answered {answer.message}"
        assert socket.is_alive(), "the connection did not stay open"
        socket.subscribe("candles", INSTRUMENT, M3)
        subscribed = probe.next_frame("the answer to a subscription on M3")
        assert subscribed.type == "subscribed", f"a subscription on M3 was answered {subscribed.message}"
