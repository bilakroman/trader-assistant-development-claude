# Kafka streams, iteration 2

Broker: one node, KRaft mode. Topics, accounts and ACLs are created explicitly
at startup by the deployment (the `kafka-init` step), never by client
auto-creation.

## Topics

| Topic | Producer | Consumers | Key | Value | Partitions | Retention |
| --- | --- | --- | --- | --- | --- | --- |
| `market.candles.v1` | `market-data` | `strategy-execution`, `gateway` | `<instrument>:<timeframe>`, e.g. `EURUSD:M5` | `candle-message.schema.json` | 1 | 1 hour |
| `strategy.events.v1` | `strategy-execution` | `gateway`, `strategy-outcomes` | `run_id` | `strategy-event-message.schema.json` | 1 | 7 days |
| `strategy.runs.v1` | `strategy-management` | `gateway` | `run_id` | `run-message.schema.json` | 1 | 1 day |

Values are UTF-8 JSON. No schema registry.

Kafka is a transport, not a store. Nothing may rely on reading old messages
from a topic for history: candles come from `market-data`, events from
`strategy-outcomes`, runs from `strategy-management`, all over REST. The longer
retention of `strategy.events.v1` exists only so that `strategy-outcomes` can
catch up after being unavailable.

## Accounts and access

The broker requires SASL/SCRAM-SHA-512 authentication on the internal listener
and enforces ACLs. Each service has its own account; passwords are secrets
(files), never in the repository.

| Account | Read | Write | Consumer group prefix |
| --- | --- | --- | --- |
| `market-data` | - | `market.candles.v1` | - |
| `strategy-execution` | `market.candles.v1` | `strategy.events.v1` | `strategy-run-` |
| `strategy-management` | - | `strategy.runs.v1` | - |
| `strategy-outcomes` | `strategy.events.v1` | - | `strategy-outcomes` |
| `gateway` | `market.candles.v1`, `strategy.events.v1`, `strategy.runs.v1` | - | `gateway-` |
| `admin` | super user: all topics and groups | all | any |

`admin` is used only by `kafka-init` and by the administrator through the
external listener `127.0.0.1:9094` (decision D-045 of the documentation
repository); no application service uses it.

Idempotent producers additionally need `IdempotentWrite` on the cluster. No
account may create or delete topics.

## Consumer groups

| Consumer | Group id | Start position for a new group |
| --- | --- | --- |
| `strategy-execution`, one per run | `strategy-run-<run_id>` | latest |
| `strategy-outcomes` worker | `strategy-outcomes` | earliest |
| `gateway`, candles | `gateway-candles-<instance_id>` | latest |
| `gateway`, strategy events | `gateway-events-<instance_id>` | latest |
| `gateway`, runs | `gateway-runs-<instance_id>` | latest |

`instance_id` is generated at process start: every gateway instance receives
every message and fans it out to its own WebSocket clients.

## Rules for `market.candles.v1`

1. For each candle the producer sends zero or more `candle.updated` messages
   and then exactly one `candle.closed` message.
2. `payload.sequence` strictly increases within a key across all messages,
   also across restarts of `market-data`: after a restart it continues from the
   highest stored sequence of the key.
3. A `candle.updated` for candle N+1 is never sent before `candle.closed` for
   candle N.
4. Candles of one key are contiguous: `open_time` of the next candle equals
   `open_time` of the previous one plus the timeframe.
5. Consumers are idempotent: a message whose `sequence` is not greater than the
   last applied one for the key is dropped.
6. `M5` and `M15` candles are aggregated from `M1` by `market-data`. An
   aggregated candle's `open_time` is aligned to its timeframe (minute divisible
   by 5 or 15). Its `open` is the `open` of its first M1 candle, `close` the
   `close` of the latest M1 version, `high` and `low` the extremes over its M1
   candles. A new version is published whenever one of its M1 candles gets a
   new version; it is closed when its last M1 candle closes.
7. After a restart `market-data` may publish versions of the candle that was in
   progress before the restart; rule 2 keeps them ordered, rule 5 keeps
   consumers correct.

## Rules for `strategy.events.v1`

1. `payload.sequence` starts at 1 for each run and increases by 1.
2. `payload.event_id` is UUIDv5 with namespace `run_id` and name equal to the
   decimal string of `sequence`. `message_id` equals `event_id`.
3. Consumers deduplicate by `event_id`. `strategy-outcomes` stores each event
   once and commits the offset only after the database write.

## Rules for `strategy.runs.v1`

1. One message per state change of a run, published by `strategy-management`
   after the change is committed to its database (from its outbox, see
   `commands.md`).
2. `payload.state_version` increases by 1 per change of one run.
   `message_id` is UUIDv5 with namespace `run_id` and name equal to the decimal
   string of `state_version`.
3. Consumers keep, per `run_id`, the representation with the highest
   `state_version` and drop older or equal ones.

## Delivery

- Producers: `acks=all`, idempotent producer enabled.
- Consumers commit offsets after the message is processed.
- Delivery is at-least-once; correctness comes from the idempotency rules above.
- A message that fails schema validation is logged with its topic, partition
  and offset at error level and skipped. It must not stop the consumer.
