# T-I4-06 market-data: M3

Complexity: standard
Depends on: T-I4-05
Can run in parallel with: T-I4-07, T-I4-08, T-I4-09

## Goal

`market-data` aggregates, stores, publishes and serves `M3` in both modes.

## Allowed paths

`services/market-data/**`, its entries in `deploy/compose.yaml`,
`deploy/.env.example` and `deploy/.env.replay.example` (`MARKET_TIMEFRAMES` only).

## Contracts

`common.schema.json` (timeframe), `streams.md` rule 6, `market-data.openapi.yaml`;
`docs/design-i4.md` ("M3 timeframe", "market-data").

## Deliverables

1. `M3` in the domain `Aggregator` with the gap, close and flush rules; order
   of publication `M3`, `M5`, `M15`, `H1`; unit tests with gaps (first,
   middle, last minute missing; whole interval missing; end of data).
2. Validation of `MARKET_TIMEFRAMES` (NC-I4-01); default `M1,M3,M5,M15,H1`.
3. Start-up building of missing M3 candles from stored M1 candles; a new
   migration only if the timeframe column is constrained.
4. REST history and the internal endpoint serve `M3`.

## Verification

- `make test` and `make lint` of the service exit 0.
- `make acceptance BASE=origin/integration/i4` (selects the `market-data` set)
  passes, including the M3 checks once T-I4-09 has merged them; before that,
  the earlier checks of the set pass.
