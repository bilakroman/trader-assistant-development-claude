# T-I4-08 web: M3

Complexity: simple
Depends on: T-I4-05
Can run in parallel with: T-I4-06, T-I4-07, T-I4-09

## Goal

The chart offers `M3` and draws events on it by the placement rule.

## Allowed paths

`services/web/**`.

## Contracts

`ws-protocol.md` (placement, not nested timeframes), `gateway.openapi.yaml`;
`docs/design-i4.md` ("web"), `docs/acceptance-i4.md` (selector `timeframe-M3`).

## Deliverables

1. Switcher `M1`, `M3`, `M5`, `M15`, `H1`; `timeframe-M3`; remembered
   timeframe accepts `M3`.
2. Marker placement on M3: unit tests including an M5 event at 10:05 drawn on
   the M3 candle of 10:03, and an H1-based event.

## Verification

- `make test` and `make lint` of the service exit 0.
- `make acceptance BASE=origin/integration/i4` (selects the `web` set) passes.
