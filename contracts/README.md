# Contracts, iteration 9

Contract set version: `1.6.0`. This directory is the single source of truth for
every interface between services. Copy it unchanged to `/contracts` of the
development repository. Iteration 9 adds the pause of the replay (the state `paused` of the source and two
requests); see the column "New in 1.6.0" and "Compatibility".

**Protected.** An implementing agent must not edit anything in this directory.
If a contract looks wrong or insufficient, stop and file a change request
(see `AGENTS.md`, "Change requests").

## Contents

| Path | What it defines | New in 1.2.0 | New in 1.3.0 | New in 1.4.0 | New in 1.5.0 | New in 1.6.0 |
| --- | --- | --- | --- | --- | --- | --- |
| `schemas/common.schema.json` | Shared types: UUID, timestamp, decimal, instrument, timeframe, source, strategy id, run state | timeframe `H1`, source `histdata` | timeframe `M3` | |  |  |
| `schemas/candle.schema.json` | Candle | optional `volume` | | |  |  |
| `schemas/candle-message.schema.json` | Message of Kafka topic `market.candles.v1` | | | |  |  |
| `schemas/strategy-event.schema.json` | Strategy event | | | `details.marker_id`, `details.marker_action`; meaning of `event_time` and `details.timeframe` | `details.marker_position`, `marker_group`, `marker_symbol`, `marker_text`, `marker_color` |  |
| `schemas/strategy-event-message.schema.json` | Message of Kafka topic `strategy.events.v1` | | | |  |  |
| `schemas/run.schema.json` | Strategy run | | | |  |  |
| `schemas/run-message.schema.json` | Message of Kafka topic `strategy.runs.v1` | | | |  |  |
| `schemas/run-command.schema.json` | RabbitMQ command `run.start`, `run.stop` | | | |  |  |
| `schemas/run-status.schema.json` | RabbitMQ executor message `run.status`, `executor.started` | | | |  |  |
| `schemas/ws-message.schema.json` | WebSocket frames between `web` and `gateway` | | | |  |  |
| `schemas/market-source.schema.json` | Answer of `GET /api/v1/source`: mode, source, instrument, replay state and cursor | yes | | |  | state `paused` |
| `schemas/error.schema.json` | Error body of every REST API | | | |  |  |
| `openapi/market-data.openapi.yaml` | Internal REST API of `market-data` | `H1`, `GET /api/v1/source`, `GET /internal/v1/imported-candles` | `M3` | |  | `POST /api/v1/source/pause`, `/resume` |
| `openapi/strategy-management.openapi.yaml` | Internal REST API of `strategy-management` | | `M3`; `H1` added (was missing, see "Compatibility") | |  |  |
| `openapi/strategy-outcomes.openapi.yaml` | Internal REST API of `strategy-outcomes` | | `M3`; `H1` added (was missing, see "Compatibility") | event details as in the schema | event details as in the schema |  |
| `openapi/gateway.openapi.yaml` | REST API of `gateway` used by `web` | `H1`, `GET /api/v1/source` | `M3` | event details as in the schema | event details as in the schema | `POST /api/v1/source/pause`, `/resume` |
| `streams.md` | Kafka topics: keys, ordering, delivery, accounts | gaps, `H1`, replay and end of data, event types, multi-key runs | `M3`: alignment and order of publication (rule 6) | a run may pass candle versions to its strategy; `strategy.events.v1` rules 5 (time and timeframe of an event) and 6 (marker actions) | `strategy.events.v1` rule 7 (marker presentation, partial `update`) | `market.candles.v1` rule 10 (pause of the replay) |
| `commands.md` | RabbitMQ topology, commands, statuses, delivery | wider `start_rejected` | | |  |  |
| `ws-protocol.md` | WebSocket protocol: session, subscriptions, loading order, reconnection, merge rules | event drawing by type, source state | marker placement on a not nested timeframe (M5 -> M3) | `strategy_events` matches by instrument only; marker actions; timeframe in the label | "Marker presentation"; visibility of markers by chart timeframe | "Replay pause" |
| `examples/` | Valid and invalid sample messages | histdata, volume, BUY/SELL/MESSAGE, source state samples | M3 candles (synthetic and histdata) | marker create, update, hide; invalid marker actions | presentation, partial update, invalid values | paused source, unknown state |
| `validate.py` | Self-check of the contract set | | | |  |  |

JSON Schema files are authoritative. The OpenAPI documents repeat the
structures for tooling; on any difference the JSON Schema wins and the
difference is a defect to report.

## General rules

1. Time: UTC, RFC 3339, `Z` suffix. Market time (`open_time`, `event_time`) and
   wall-clock time (`produced_at`, `issued_at`, `occurred_at`, `created_at`,
   `updated_at`, `started_at`, `stopped_at`) are different things and are never mixed.
2. Ranges are half-open: `from <= t < to`.
3. Prices are decimal strings. Never parse them into binary floating point
   inside domain code; convert to a number only at the chart rendering edge.
4. Identifiers are UUIDs. An identifier is assigned once and never changes.
5. Producers must send only what the schema allows (`additionalProperties: false`).
   Consumers must ignore unknown fields in `details` and must not fail on an
   unknown event `type`: such an event is kept and passed on.
6. Every REST request carries `X-Correlation-Id`; a service generates one if it
   is absent or not a UUID, returns it in the response and writes it to every
   log line of the request. Services pass it on to the services they call.
7. Errors use `application/problem+json` and the codes of `error.schema.json`.
8. Every service exposes `/health/live`, `/health/ready` and `/metrics` on its
   internal port. `/metrics` is never reachable through `web`.

## Compatibility

Contract set 1.3.0 is a compatible extension of 1.2.0 (and so of 1.1.0 and 1.0.0): every 1.0.0, 1.1.0 and 1.2.0
example still validates, new fields are optional or belong to new messages, new enum
values were reserved or are additions consumers must tolerate. A consumer
written for 1.0.0 must treat an unknown error `code` like `INTERNAL_ERROR`.

Compatible changes of 1.2.0: new enum values `H1` and `histdata` (consumers must tolerate unknown values of both and show them as received), optional `volume`, a new endpoint and a new schema, and rule 4 of `market.candles.v1` now allows gaps of the source.

Changes of 1.6.0 (iteration 9): a new value `paused` of `state` in `market-source.schema.json`, two new
requests of `market-data` and `gateway`, rule 10 of `market.candles.v1`. Messages of the topics and of the
WebSocket do not change. Consumers of `GET /api/v1/source`, checked on `main` of the development repository
(`32c20fb`): `web` accepts only `running` and `finished` and changes in the same iteration;
`strategy-execution` reads `mode`, `cursor_time`, `data_first_time` and ignores `state`; `gateway` passes the
answer unchanged.

Changes of 1.5.0 (iteration 8): the schemas stay compatible (five optional fields of `details`; every earlier
example still validates). One drawing rule changes meaning (`ws-protocol.md`, "Marker presentation"): the label
of a `MARKER` is `marker_symbol`, else `marker_text`, else `●`; `content.text` moves to the tooltip. Producers
that send none of the new fields are shown as `●`. Consumers that only pass or store events (`gateway`,
`strategy-outcomes`) need no change; `web` changes in the same iteration. The visibility rule of markers by chart
timeframe was already in `web` since iteration 7 and is written down here.

Changes of 1.4.0 (iteration 7): the schemas stay compatible (two optional fields of `details`, which consumers already had to keep as unknown fields; every earlier example still validates). Two rules change meaning: `event_time` and `details.timeframe` of an event relate to the candle and the timeframe of the event, which may differ from the closed candle of the main timeframe (`streams.md`, `strategy.events.v1` rule 5), and the `strategy_events` subscription matches by instrument only (`ws-protocol.md`). A consumer that filtered events by `details.timeframe` would miss events of other timeframes; the only such consumer, `gateway`, changes in the same iteration, together with the producer and the page. The topic name stays `strategy.events.v1` because no message changes its shape. Strategies that decide on closed candles of the main timeframe produce the same events as before.

Compatible changes of 1.3.0: new timeframe `M3` (consumers must tolerate unknown timeframes and show them as received); the `Timeframe` enum of `strategy-management.openapi.yaml` and `strategy-outcomes.openapi.yaml` now lists every value of `common.schema.json` (`H1` was missing there since 1.2.0; the JSON Schema was authoritative and already had it). MVP extends this set compatibly again: start parameters, historical mode,
several runs, event filters, gap information in candle history. Anything else
is a breaking change and requires a new major version of the affected contract.
