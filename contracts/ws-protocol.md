# WebSocket protocol, iteration 1

Endpoint: `GET /ws` on `gateway`, reached by the browser through the `web`
container. Text frames; each frame is one JSON object defined in
`schemas/ws-message.schema.json`.

No authentication in iteration 1. The handshake passes through the gateway
access guard, which allows every connection in this iteration and is the place
where session checks are added in iteration 2.

## Subscription

The client sends:

```json
{"action": "subscribe", "subscription": {"channel": "candles", "instrument": "EURUSD", "timeframe": "M1"}}
```

The server answers `{"type": "subscribed", "subscription": {...}}` and then
pushes matching messages:

| Channel | Server message | Payload |
| --- | --- | --- |
| `candles` | `{"type": "candle", "payload": Candle}` | Every candle version from `market.candles.v1` for the instrument and timeframe |
| `strategy_events` | `{"type": "strategy_event", "payload": StrategyEvent}` | Every event from `strategy.events.v1` whose `details.instrument` and `details.timeframe` match |

`unsubscribe` stops the flow and is answered with `unsubscribed`. An invalid
frame is answered with `{"type": "error", ...}`; the connection stays open.

The server sends only messages produced after the subscription. It never
replays earlier candles or events (decision D-019 of the documentation
repository: earlier markers are not restored in iteration 1).

## Page loading order

The client must avoid both gaps and duplicates between REST history and the
live flow:

1. Open the WebSocket and subscribe to `candles` and `strategy_events`.
2. Buffer incoming messages; do not draw them yet.
3. After both `subscribed` answers arrive, request `GET /api/v1/candles`.
4. Draw the REST candles, then apply the buffered messages, then apply live
   messages as they arrive.

## Merge rules

- Candle identity is `(instrument, timeframe, open_time)`. For one identity the
  version with the highest `sequence` wins; a version with a lower or equal
  `sequence` is ignored.
- Strategy events are deduplicated by `event_id`.
- A marker is drawn at the candle whose `open_time` equals the event's
  `event_time`.

## Backpressure

The gateway keeps a bounded outgoing buffer per connection (default 1000
messages). When it overflows, the gateway closes the connection with code 1013.
Iteration 1 does not require automatic reconnection in the browser.
