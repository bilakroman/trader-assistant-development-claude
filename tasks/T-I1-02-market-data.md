# T-I1-02 market-data service

Complexity: standard
Depends on: T-I1-01
Can run in parallel with: T-I1-03, T-I1-04, T-I1-05

## Goal

The `market-data` service of `docs/design.md`: deterministic synthetic candles,
in-memory history, REST history, candle stream to Kafka.

## Allowed paths

`services/market-data/**`, the `market-data` entry of `deploy/compose.yaml`,
`deploy/.env.example` (market-data variables only).

## Contracts

`contracts/schemas/candle.schema.json`, `candle-message.schema.json`,
`error.schema.json`, `contracts/openapi/market-data.openapi.yaml`,
`contracts/streams.md` (rules for `market.candles.v1`).

## Deliverables

1. Domain: `Candle`, `Generator`, `Timeline` with unit tests, including:
   determinism (same seed and index give the same candle across two process
   runs), candle invariants, continuity (`open` of N+1 equals `close` of N),
   prices rendered with exactly 5 decimals.
2. Ports and adapters as listed in `docs/design.md`.
3. REST handler for `GET /api/v1/candles` with validation, range and limit
   semantics of the OpenAPI document, correlation id handling, problem+json errors.
4. Health endpoints.
5. Dockerfile: multi-stage, non-root, pinned base.
6. Tests: unit tests for domain and application; an integration test that
   starts the service against the compose broker and checks the stream rules
   1-4 of `contracts/streams.md` over at least 3 candles, validating each
   message against the schema.

## Verification

- `make test` and `make lint` exit 0.
- `make up` brings `market-data` to healthy.
- `curl` to `/api/v1/candles?instrument=EURUSD&timeframe=M1` from inside the
  network returns 300 or more candles that validate against the schema.
- The integration test passes.
- Container memory after 2 minutes is below 96 MiB.
