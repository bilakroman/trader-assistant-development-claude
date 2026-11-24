# Contracts, iteration 3

Contract set version: `1.2.0`. This directory is the single source of truth for
every interface between services. Copy it unchanged to `/contracts` of the
development repository, replacing the iteration 2 set (`1.1.0`).

**Protected.** An implementing agent must not edit anything in this directory.
If a contract looks wrong or insufficient, stop and file a change request
(see `AGENTS.md`, "Change requests").

## Contents

| Path | What it defines | New in 1.2.0 |
| --- | --- | --- |
| `schemas/common.schema.json` | Shared types: UUID, timestamp, decimal, instrument, timeframe, source, strategy id, run state | timeframe `H1`, source `histdata` |
| `schemas/candle.schema.json` | Candle | optional `volume` |
| `schemas/candle-message.schema.json` | Message of Kafka topic `market.candles.v1` | |
| `schemas/strategy-event.schema.json` | Strategy event | |
| `schemas/strategy-event-message.schema.json` | Message of Kafka topic `strategy.events.v1` | |
| `schemas/run.schema.json` | Strategy run | |
| `schemas/run-message.schema.json` | Message of Kafka topic `strategy.runs.v1` | |
| `schemas/run-command.schema.json` | RabbitMQ command `run.start`, `run.stop` | |
| `schemas/run-status.schema.json` | RabbitMQ executor message `run.status`, `executor.started` | |
| `schemas/ws-message.schema.json` | WebSocket frames between `web` and `gateway` | |
| `schemas/market-source.schema.json` | Answer of `GET /api/v1/source`: mode, source, instrument, replay state and cursor | yes |
| `schemas/error.schema.json` | Error body of every REST API | |
| `openapi/market-data.openapi.yaml` | Internal REST API of `market-data` | `H1`, `GET /api/v1/source`, `GET /internal/v1/imported-candles` |
| `openapi/strategy-management.openapi.yaml` | Internal REST API of `strategy-management` | |
| `openapi/strategy-outcomes.openapi.yaml` | Internal REST API of `strategy-outcomes` | |
| `openapi/gateway.openapi.yaml` | REST API of `gateway` used by `web` | `H1`, `GET /api/v1/source` |
| `streams.md` | Kafka topics: keys, ordering, delivery, accounts | gaps, `H1`, replay and end of data, event types, multi-key runs |
| `commands.md` | RabbitMQ topology, commands, statuses, delivery | wider `start_rejected` |
| `ws-protocol.md` | WebSocket protocol: session, subscriptions, loading order, reconnection, merge rules | event drawing by type, source state |
| `examples/` | Valid and invalid sample messages | histdata, volume, BUY/SELL/MESSAGE, source state samples |
| `validate.py` | Self-check of the contract set | |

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

Contract set 1.2.0 is a compatible extension of 1.1.0 (and so of 1.0.0): every 1.0.0 and 1.1.0
example still validates, new fields are optional or belong to new messages, new enum
values were reserved or are additions consumers must tolerate. A consumer
written for 1.0.0 must treat an unknown error `code` like `INTERNAL_ERROR`.

Compatible changes of 1.2.0: new enum values `H1` and `histdata` (consumers must tolerate unknown values of both and show them as received), optional `volume`, a new endpoint and a new schema, and rule 4 of `market.candles.v1` now allows gaps of the source. MVP extends this set compatibly again: start parameters, historical mode,
several runs, event filters, gap information in candle history. Anything else
is a breaking change and requires a new major version of the affected contract.
