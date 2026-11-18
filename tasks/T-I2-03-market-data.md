# T-I2-03 market-data: PostgreSQL, M5 and M15

Complexity: standard
Depends on: T-I2-01
Can run in parallel with: T-I2-02, T-I2-04 .. T-I2-08

## Goal

`market-data` stores candles in PostgreSQL, aggregates M5 and M15 from M1,
continues after a restart, answers 404 for streams it does not serve, and
exposes metrics.

## Allowed paths

`services/market-data/**`, the `market-data` entry of `deploy/compose.yaml`,
`deploy/.env.example` (market-data variables only).

## Contracts

`candle.schema.json`, `candle-message.schema.json`, `error.schema.json`,
`openapi/market-data.openapi.yaml`, `streams.md` (rules for
`market.candles.v1`, especially 2, 6 and 7).

## Deliverables

1. Domain: `Aggregator`, `Timeframe` with unit tests: aggregation of a full
   and a partial interval, alignment, versions of an aggregated candle while
   its M1 candles progress, closing with the last M1 candle.
2. `PostgresCandleStore` with migrations; upsert by identity keeping the
   higher `sequence`; batch insert of the initial history.
3. Start-up behaviour 1 and 2 of `docs/design.md`; publication order of
   behaviour 3.
4. 404 `NOT_FOUND` for an unknown instrument or an unserved timeframe.
5. `/metrics` with the metrics of `docs/design.md`.
6. Integration test against the compose PostgreSQL and broker: history of
   4500 M1 / 900 M5 / 300 M15 after first start; rules 1-6 of
   `market.candles.v1` over at least one full M15 interval with a short
   interval setting; restart continues `open_time` and `sequence` of every key.

## Verification

- `make test` and `make lint` exit 0.
- `make up` brings `market-data` to healthy; first start with an empty
  database completes within 60 s.
- `curl` from inside the network: M1, M5 and M15 each return 300 candles that
  validate; `GBPUSD` returns 404 problem+json.
- The integration test passes.
- Container memory after 5 minutes is below 96 MiB.
