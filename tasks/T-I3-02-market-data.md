# T-I3-02 market-data: import, replay, H1, source state

Complexity: standard
Depends on: -
Can run in parallel with: T-I3-01, T-I3-03, T-I3-05

## Goal

`market-data` imports CSV files idempotently, replays the imported M1 candles of
one instrument with the pace, restart and end-of-data rules, aggregates M5, M15
and H1 with gaps, and answers `GET /api/v1/source` and
`GET /internal/v1/imported-candles`.

## Allowed paths

`services/market-data/**`, the `market-data` and `market-data-import` entries
of `deploy/compose.yaml`, `deploy/.env.example` (market-data variables only).

## Contracts

`candle.schema.json`, `candle-message.schema.json`, `market-source.schema.json`,
`error.schema.json`, `openapi/market-data.openapi.yaml`, `streams.md` (rules 2,
4, 6, 8, 9 of `market.candles.v1`), `docs/design-i3.md` ("Market data").

## Deliverables

1. Domain: `Aggregator` with gaps and `H1`, `Flush`, volume rule; `Timeframe`
   gets H1. Unit tests: every rule of `streams.md` 6, gaps at the start, middle
   and end of an interval, an interval without candles, a whole missing hour,
   flush, publication order, iteration 2 cases unchanged.
2. Migrations of `design-i3.md` ("Storage") with data kept for existing rows.
3. `CandleFeed` port, `GeneratorFeed` (existing behaviour), `ReplayFeed`; the
   application loop shared; replay rules 1-10 of the design; modes and their
   validation (NC-I3-03).
4. Import binary, `market-data-import` image entry, rules 1-7 of the design;
   unit tests of the CSV reader (every invalid case of the acceptance fixtures),
   integration test of idempotency against the compose PostgreSQL.
5. `GET /api/v1/source`, `GET /internal/v1/imported-candles` with
   `H1`; `404` rules; metrics.
6. Integration test against compose PostgreSQL and Kafka: replay of a small
   fixture at a high rate; stream rules of AC-I3-07; end of data; restart in
   both modes.

## Verification

- `make test` and `make lint` exit 0.
- The integration test passes; every observed message validates.
- Import of one real-size file (a generated 700 000-row file) under 90 s and
  within 128 MiB; second run all `unchanged`.
- `market-data` memory in replay at the default rate after 5 minutes is below
  128 MiB.
