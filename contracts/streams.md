# Kafka streams, iteration 4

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

A run of `strategy-execution` reads the topic once, in its own group, and keeps
the messages whose key is the run's instrument with the run's main timeframe or
one of the strategy's extra timeframes (from iteration 3; the strategy declares
them). Because all keys share one partition, rule 6 of `market.candles.v1`
gives the run a consistent view: when a closed main candle arrives, every
closed candle of the extra timeframes up to that moment has already arrived.
From contract set 1.4.0 a run may also pass the `candle.updated` versions of
its keys to its strategy, in the order of the topic (rule 6 of
`market.candles.v1` keeps that order across timeframes); which versions a
strategy receives is declared by the strategy (`design` of the development
repository), and a strategy that declares nothing receives the closed candles
of its main timeframe as before.

## Rules for `market.candles.v1`

1. For each candle the producer sends zero or more `candle.updated` messages
   and then exactly one `candle.closed` message.
2. `payload.sequence` strictly increases within a key across all messages,
   also across restarts of `market-data`: after a restart it continues from the
   highest stored sequence of the key.
3. A `candle.updated` for candle N+1 is never sent before `candle.closed` for
   candle N.
4. Candles of one key are contiguous: `open_time` of the next candle equals
   `open_time` of the previous one plus the timeframe, **except for gaps of the
   data source** (from contract set 1.2.0): a source with `source = histdata`
   has no candles for minutes without trades and at weekends, and gaps are not
   filled (D-055). Then the next candle of a key has a later `open_time` than
   the previous one plus the timeframe, never an earlier one. Sources with
   `source = synthetic` have no gaps.
5. Consumers are idempotent: a message whose `sequence` is not greater than the
   last applied one for the key is dropped.
6. `M3` (from contract set 1.3.0), `M5`, `M15` and `H1` candles are aggregated
   from `M1` by `market-data`. An aggregated candle's `open_time` is aligned to
   its timeframe (minute divisible by 3, by 5, by 15, or zero for `H1`, in UTC;
   an `M3` interval never crosses a full hour because 60 is divisible by 3). Its `open` is the `open` of its first
   M1 candle, `close` the `close` of the latest M1 version, `high` and `low` the
   extremes over its M1 candles; M1 candles missing from a gap are simply
   absent from the aggregate. A new version is published whenever one of its
   M1 candles gets a new version. It is closed when its last M1 slot closes, or
   - when that slot has no candle - as soon as an M1 candle of a later interval
   (or the end of the data, see rule 9) is known; an interval without any M1
   candle yields no aggregated candle. After an M1 version `market-data`
   publishes its aggregates in the order `M3`, `M5`, `M15`, `H1` (rule 3 therefore
   also holds across timeframes: a consumer that has seen a closed candle of any
   key has seen every candle of finer keys up to the same moment).
7. After a restart `market-data` may publish versions of the candle that was in
   progress before the restart; rule 2 keeps them ordered, rule 5 keeps
   consumers correct.

8. Replay (from contract set 1.2.0): with `source = histdata` the M1 candles come
   from imported data, not from a generator. Each M1 candle is published as one
   `candle.closed` message (no `candle.updated`: the data has no intra-minute
   path); aggregated candles still go through their `candle.updated` versions.
   `payload.sequence` is assigned by `market-data` at publication exactly as for
   generated candles. Candles are published strictly in `open_time` order; the
   replay never publishes a candle from the future of its cursor.
9. End of data and restart of the replay: after the last M1 candle of the
   instrument has been published, `market-data` closes every aggregated candle
   still open (publishing its `candle.closed`) and then publishes nothing more.
   The state is visible in `GET /api/v1/source` as `finished`. When the replay
   starts again from the configured start (D-059, `REPLAY_ON_RESTART=from-start`),
   `payload.sequence` of every key keeps increasing (rule 2) while `open_time`
   goes back to the start: the stream is **rewound**. A consumer that receives a
   candle of a key whose `open_time` is earlier than the previous candle of that
   key treats it as a rewind, not as an error (see `ws-protocol.md` for the page
   and `commands.md` for a run).

10. Pause of the replay (from contract set 1.6.0, `POST /api/v1/source/pause`).
    The pause takes effect at a minute boundary: before the answer is sent, every
    version of every timeframe that belongs to the last published M1 candle has
    been published. After the answer and until `POST /api/v1/source/resume`
    nothing is published to `market.candles.v1` and `cursor_time` does not
    change. On resume the replay continues with the next M1 candle: no candle is
    skipped or repeated, `payload.sequence` of every key continues without a gap,
    and the configured speed counts from the moment of the resume (no burst to
    catch up the paused time). The pause is not stored: after a restart of
    `market-data` the replay follows rule 9 and is not paused. A pause is not a
    delay of a candle: a consumer must not treat versions as missed or late
    because of it.

## Rules for `strategy.events.v1`

1. `payload.sequence` starts at 1 for each run and increases by 1.
2. `payload.event_id` is UUIDv5 with namespace `run_id` and name equal to the
   decimal string of `sequence`. `message_id` equals `event_id`.
3. Consumers deduplicate by `event_id`. `strategy-outcomes` stores each event
   once and commits the offset only after the database write.

4. Event types from iteration 3 (the schema listed all four since 1.0.0):
   `MARKER` information mark; `BUY` and `SELL` signals, which carry
   `details.price` and may carry `details.stop_loss` and `details.take_profit`;
   `MESSAGE` a text message.

5. Time and timeframe of an event (changed in contract set 1.4.0, replaces the
   time rule of item 4 of 1.2.0 and 1.3.0): `event_time` is the `open_time` of
   the candle of the run's main timeframe **to which the event relates**; that
   candle may still be open (a strategy may decide on a `candle.updated`
   version). `details.timeframe` is the timeframe **to which the event
   relates**, which may differ from the run's main timeframe (for example an
   event about a level of `H1` from a run whose main timeframe is `M1` carries
   `details.timeframe` = `H1`). A strategy never uses data that had not
   arrived at the moment of its decision (no look-ahead); the rule "only
   closed candles" of 1.2.0 and 1.3.0 is removed. The strategies that decide
   on closed candles of the main timeframe produce the same events as under
   1.3.0: their events relate to that candle and that timeframe.
6. Marker actions (new in contract set 1.4.0): a `MARKER` event may carry
   `details.marker_id` and `details.marker_action` (`create`, `update`,
   `hide`); `strategy-event.schema.json` defines them and `ws-protocol.md`
   ("Marker actions") says how the page applies them. Events stay immutable:
   an `update` or a `hide` is a new event of the same run that refers to the
   marker of an earlier `create` by its `marker_id`. A `MARKER` event without
   `marker_action` is a separate marker, as before.
7. Marker presentation (new in contract set 1.5.0): a `MARKER` event may carry
   `details.marker_position`, `details.marker_group`, `details.marker_symbol`,
   `details.marker_text` and `details.marker_color`
   (`strategy-event.schema.json`; drawing: `ws-protocol.md`, "Marker
   presentation"). An `update` may carry only the fields that change: an absent
   field of these five keeps the value the marker had. Every other field is
   sent as before, on every event: `content.text`, `details.instrument`,
   `details.timeframe`, `marker_id`, `marker_action`. An empty string is a value
   like any other: it replaces the previous value of the field.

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
