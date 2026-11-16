# Contracts, iteration 2

Contract set version: `1.1.0`. This directory is the single source of truth for
every interface between services. Copy it unchanged to `/contracts` of the
development repository, replacing the iteration 1 set (`1.0.0`).

**Protected.** An implementing agent must not edit anything in this directory.
If a contract looks wrong or insufficient, stop and file a change request
(see `AGENTS.md`, "Change requests").

## Contents

| Path | What it defines | New in 1.1.0 |
| --- | --- | --- |
| `schemas/common.schema.json` | Shared types: UUID, timestamp, decimal, instrument, timeframe, source, strategy id, run state | strategy id, run state |
| `schemas/candle.schema.json` | Candle | |
| `schemas/candle-message.schema.json` | Message of Kafka topic `market.candles.v1` | |
| `schemas/strategy-event.schema.json` | Strategy event | |
| `schemas/strategy-event-message.schema.json` | Message of Kafka topic `strategy.events.v1` | |
| `schemas/run.schema.json` | Strategy run | yes |
| `schemas/run-message.schema.json` | Message of Kafka topic `strategy.runs.v1` | yes |
| `schemas/run-command.schema.json` | RabbitMQ command `run.start`, `run.stop` | yes |
| `schemas/run-status.schema.json` | RabbitMQ executor message `run.status`, `executor.started` | yes |
| `schemas/ws-message.schema.json` | WebSocket frames between `web` and `gateway` | `runs` channel, `run` message |
| `schemas/error.schema.json` | Error body of every REST API | codes `UNAUTHORIZED`, `FORBIDDEN`, `CONFLICT` |
| `openapi/market-data.openapi.yaml` | Internal REST API of `market-data` | 404, `/metrics` |
| `openapi/strategy-management.openapi.yaml` | Internal REST API of `strategy-management` | yes |
| `openapi/strategy-outcomes.openapi.yaml` | Internal REST API of `strategy-outcomes` | yes |
| `openapi/gateway.openapi.yaml` | REST API of `gateway` used by `web` | session, runs, events, 401, 404, 409 |
| `streams.md` | Kafka topics: keys, ordering, delivery, accounts | `strategy.runs.v1`, accounts, retention |
| `commands.md` | RabbitMQ topology, commands, statuses, delivery | yes |
| `ws-protocol.md` | WebSocket protocol: session, subscriptions, loading order, reconnection, merge rules | session, `runs`, reconnection |
| `examples/` | Valid and invalid sample messages | run, command, status, error samples |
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

Contract set 1.1.0 is a compatible extension of 1.0.0: every 1.0.0 example
still validates, new fields are optional or belong to new messages, new enum
values were reserved or are additions consumers must tolerate. A consumer
written for 1.0.0 must treat an unknown error `code` like `INTERNAL_ERROR`.

MVP extends this set compatibly again: start parameters, historical mode,
several runs, event filters, gap information in candle history. Anything else
is a breaking change and requires a new major version of the affected contract.
