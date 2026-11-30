# T-I4-07 gateway, strategy services: M3

Complexity: simple
Depends on: T-I4-05
Can run in parallel with: T-I4-06, T-I4-08, T-I4-09

## Goal

`gateway`, `strategy-execution`, `strategy-management` and `strategy-outcomes`
accept `M3` wherever they accept a timeframe.

## Allowed paths

`services/gateway/**`, `services/strategy-execution/**`,
`services/strategy-management/**`, `services/strategy-outcomes/**`.

## Contracts

`common.schema.json`, `gateway.openapi.yaml`, `strategy-management.openapi.yaml`,
`strategy-outcomes.openapi.yaml`, `ws-protocol.md`; `docs/design-i4.md`
("M3 timeframe").

## Deliverables

1. Every timeframe validation reads the contract enum; hard-coded lists
   removed; tests for `M3` and for a rejected unknown value.
2. `strategy-execution`: `Timeframe` accepts `M3`; unit tests of a test
   strategy with `M3` as main and as extra timeframe (subscription keys,
   warm-up, calls). No new demo strategy.

## Verification

- `make test` and `make lint` of the four services exit 0.
- `make acceptance BASE=origin/integration/i4` (selects the four service sets)
  passes.
