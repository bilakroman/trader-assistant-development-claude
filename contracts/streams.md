# Kafka streams, iteration 1

Broker: one node, KRaft mode. Topics are created explicitly at startup by the
deployment (an init step), never by client auto-creation.

## Topics

| Topic | Producer | Consumers | Key | Value | Partitions | Retention |
| --- | --- | --- | --- | --- | --- | --- |
| `market.candles.v1` | `market-data` | `strategy-execution`, `gateway` | `<instrument>:<timeframe>`, e.g. `EURUSD:M1` | `candle-message.schema.json` | 1 | 1 hour |
| `strategy.events.v1` | `strategy-execution` | `gateway` | `run_id` | `strategy-event-message.schema.json` | 1 | 1 hour |

Values are UTF-8 JSON. No schema registry.

Kafka is a transport, not a store. Nothing may rely on reading old messages
from a topic: history comes from REST.

## Consumer groups

| Consumer | Group id | Start position |
| --- | --- | --- |
| `strategy-execution`, one per run | `strategy-run-<run_id>` | latest |
| `gateway`, candles | `gateway-candles-<instance_id>` | latest |
| `gateway`, strategy events | `gateway-events-<instance_id>` | latest |

`instance_id` is generated at process start: every gateway instance receives
every message and fans it out to its own WebSocket clients.

## Rules for `market.candles.v1`

1. For each candle the producer sends zero or more `candle.updated` messages
   and then exactly one `candle.closed` message.
2. `payload.sequence` strictly increases within a key across all messages.
3. A `candle.updated` for candle N+1 is never sent before `candle.closed` for
   candle N.
4. Candles of one key are contiguous: `open_time` of the next candle equals
   `open_time` of the previous one plus the timeframe.
5. Consumers are idempotent: a message whose `sequence` is not greater than the
   last applied one for the key is dropped.

## Rules for `strategy.events.v1`

1. `payload.sequence` starts at 1 for each run and increases by 1.
2. `payload.event_id` is UUIDv5 with namespace `run_id` and name equal to the
   decimal string of `sequence`. `message_id` equals `event_id`.
3. Consumers deduplicate by `event_id`.

## Delivery

- Producers: `acks=all`, idempotent producer enabled.
- Consumers commit offsets after the message is processed.
- Delivery is at-least-once; correctness comes from the idempotency rules above.
- A message that fails schema validation is logged with its topic, partition
  and offset at error level and skipped. It must not stop the consumer.
