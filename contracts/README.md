# Contracts, iteration 1

Contract set version: `1.0.0`. This directory is the single source of truth for
every interface between services. Copy it unchanged to `/contracts` of the
development repository.

**Protected.** An implementing agent must not edit anything in this directory.
If a contract looks wrong or insufficient, stop and file a change request
(see `AGENTS.md`, "Change requests").

## Contents

| Path | What it defines |
| --- | --- |
| `schemas/common.schema.json` | Shared types: UUID, timestamp, decimal, instrument, timeframe, source |
| `schemas/candle.schema.json` | Candle |
| `schemas/candle-message.schema.json` | Message of Kafka topic `market.candles.v1` |
| `schemas/strategy-event.schema.json` | Strategy event |
| `schemas/strategy-event-message.schema.json` | Message of Kafka topic `strategy.events.v1` |
| `schemas/ws-message.schema.json` | WebSocket frames between `web` and `gateway` |
| `schemas/error.schema.json` | Error body of every REST API |
| `openapi/market-data.openapi.yaml` | Internal REST API of `market-data` |
| `openapi/gateway.openapi.yaml` | REST API of `gateway` used by `web` |
| `streams.md` | Kafka topics: keys, ordering, delivery rules |
| `ws-protocol.md` | WebSocket protocol: subscription, loading order, merge rules |
| `examples/` | Valid and invalid sample messages |
| `validate.py` | Self-check of the contract set |

JSON Schema files are authoritative. The OpenAPI documents repeat the candle and
error structures for tooling; on any difference the JSON Schema wins and the
difference is a defect to report.

## General rules

1. Time: UTC, RFC 3339, `Z` suffix. Market time (`open_time`, `event_time`) and
   wall-clock time (`produced_at`) are different things and are never mixed.
2. Ranges are half-open: `from <= t < to`.
3. Prices are decimal strings. Never parse them into binary floating point
   inside domain code; convert to a number only at the chart rendering edge.
4. Identifiers are UUIDs. An identifier is assigned once and never changes.
5. Producers must send only what the schema allows (`additionalProperties: false`).
   Consumers must ignore unknown fields in `details` and must not fail on an
   unknown event `type`: such an event is kept and passed on.
6. Every REST request carries `X-Correlation-Id`; a service generates one if it
   is absent, returns it in the response and writes it to every log line of the
   request.
7. Errors use `application/problem+json` and the codes of `error.schema.json`.

## Compatibility

Iteration 2 and MVP extend this set compatibly: new optional fields, new
endpoints, new topics, new enum values already reserved here (`M5`, `M15`,
`BUY`, `SELL`, `MESSAGE`, `provider`). Anything else is a breaking change and
requires a new major version of the affected contract.
