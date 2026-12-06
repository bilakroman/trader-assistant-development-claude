"""Checks of the gateway set: an unavailable upstream and the outgoing buffer (they change the set's
containers, so they run last).

Moved parts:
- NC-I1-02: with market-data stopped, GET candles through the gateway is 502 UPSTREAM_UNAVAILABLE, retryable;
  the gateway stays alive (the iteration 1 check had no test of its own in the iteration 3 suite). The source
  proxy answers the same (design-i3.md, gateway). Afterwards candles are served again.
- AC-I2-10, buffer part: with WS_OUT_BUFFER=5 the gateway closes a connection whose outgoing buffer overflows
  with code 1013 (ws-protocol.md, "Backpressure"; ws_buffer_overflow_total counts it), the session stays valid
  and a new connection of it subscribes and receives the candles published afterwards. The page's reconnection
  without reload and its data equal to REST are in the web set; the gateway restart with an active run in the
  system set (old test: checks/test_i2_chart.py::test_AC_I2_10, which flooded the page's socket with 40
  invalid frames).
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from websockets.exceptions import ConnectionClosed

from acceptance.account import ThrowawayAccount
from acceptance.bridge import HostBridge
from acceptance.candlefeed import CandleFeed
from acceptance.collector import FrameCollector
from acceptance.contracts import ContractValidator
from acceptance.gatewayset import GatewayMetrics, Subscribers
from acceptance.oracle import format_utc
from acceptance.polling_http import HealthProbe
from acceptance.rest import GatewayApi
from acceptance.websocket import WebSocketSession

WEBSOCKET_URL = "ws://gateway:8080/ws"
GATEWAY_LIVE_URL = "http://gateway:8080/health/live"
INSTRUMENT = "EURUSD"
CANDLES_PATH = "/api/v1/candles"
SOURCE_PATH = "/api/v1/source"
SESSION_PATH = "/api/v1/session"
BRIDGE_TIMEOUT_S = 180.0
SMALL_BUFFER = "5"
DEFAULT_BUFFER = "1000"
FLOOD_FRAMES = 40
FLOOD_BURSTS = 25
CLOSE_WAIT_S = 2.0
TRY_AGAIN_LATER = 1013
OVERFLOW_COUNTER = "ws_buffer_overflow_total"
RELAY_TIMEOUT_S = 30.0
AFTER_RECONNECT_MINUTES = 5
HTTP_OK = 200
HTTP_BAD_GATEWAY = 502


@pytest.mark.kind("behaviour")
def test_NC_I1_02_market_data_stopped_answers_502_and_the_gateway_stays_alive(
    api: GatewayApi, bridge: HostBridge
) -> None:
    """Candles (and the source) answer 502 UPSTREAM_UNAVAILABLE, retryable; the gateway stays alive."""
    params = {"instrument": INSTRUMENT, "timeframe": "M1"}
    bridge.perform("stop-market-data", BRIDGE_TIMEOUT_S)
    try:
        for path, query in ((CANDLES_PATH, params), (SOURCE_PATH, None)):
            reply = api.call("GET", path, params=query)
            assert reply.status_code == HTTP_BAD_GATEWAY, f"{path}: {reply.status_code} {reply.body}"
            assert reply.body["code"] == "UPSTREAM_UNAVAILABLE", f"{path}: {reply.body}"
            assert reply.body["retryable"] is True, f"{path}: {reply.body}"
        assert HealthProbe(GATEWAY_LIVE_URL).is_ok(), "the gateway is not alive"
    finally:
        bridge.perform("start-market-data", BRIDGE_TIMEOUT_S)
    assert api.call("GET", CANDLES_PATH, params=params).status_code == HTTP_OK, "candles not served again"


@pytest.mark.kind("behaviour")
def test_AC_I2_10_buffer_overflow_closes_with_1013_and_a_new_connection_works(
    validator: ContractValidator,
    anonymous: GatewayApi,
    account: ThrowawayAccount,
    bridge: HostBridge,
    metrics: GatewayMetrics,
    candle_feed: CandleFeed,
) -> None:
    """WS_OUT_BUFFER=5: an overflow closes the connection with 1013; the session and a new connection work."""
    bridge.perform("gateway-buffer", BRIDGE_TIMEOUT_S, {"BUFFER": SMALL_BUFFER})
    try:
        api = anonymous
        assert api.login(account).status_code == HTTP_OK
        overflows_before = metrics.counter(OVERFLOW_COUNTER)
        code = None
        with WebSocketSession(WEBSOCKET_URL, validator, "ws:ac-i2-10-flood", cookie=api.cookie) as socket:
            socket.subscribe("candles", INSTRUMENT, "M1")
            for _ in range(FLOOD_BURSTS):
                try:
                    for _ in range(FLOOD_FRAMES):
                        socket.send_unvalidated("flood: not a frame")
                except ConnectionClosed:
                    pass
                code = socket.wait_closed(CLOSE_WAIT_S)
                if code is not None:
                    break
        assert code == TRY_AGAIN_LATER, f"the overflowing connection was closed with {code}"
        assert metrics.counter(OVERFLOW_COUNTER) > overflows_before, f"{OVERFLOW_COUNTER} did not grow"
        assert api.call("GET", SESSION_PATH).status_code == HTTP_OK, "the overflow ended the session"
        waiting = Subscribers(RELAY_TIMEOUT_S)
        with FrameCollector(
            WEBSOCKET_URL, validator, str(api.cookie), [("candles", INSTRUMENT, "M1")], "ws:ac-i2-10-again"
        ) as collector:
            waiting.subscribed(collector, 1, "the new connection")
            first = candle_feed.messages[0].candle.open_time
            end = candle_feed.boundary_after(first + timedelta(minutes=AFTER_RECONNECT_MINUTES))
            expected = [
                format_utc(m.candle.open_time)
                for m in candle_feed.messages[:end]
                if m.candle.timeframe == "M1"
            ]
            candle_feed.publish_until(end)
            relayed = waiting.payloads(collector, "candle", len(expected), "the candles after the overflow")
            assert [str(candle["open_time"]) for candle in relayed] == expected, (
                f"relayed {[c['open_time'] for c in relayed]}, published {expected}"
            )
    finally:
        bridge.perform("gateway-buffer", BRIDGE_TIMEOUT_S, {"BUFFER": DEFAULT_BUFFER})
