# T-I3-04 strategy-management and gateway adjustments

Complexity: simple
Depends on: -
Can run in parallel with: T-I3-01, T-I3-02, T-I3-03, T-I3-05

## Goal

`strategy-management` checks the configured strategy; `gateway` proxies the
source state and accepts `H1` and any instrument everywhere.

## Allowed paths

`services/strategy-management/**`, `services/gateway/**`, their entries in
`deploy/compose.yaml`, `deploy/.env.example` (their variables only).

## Contracts

`gateway.openapi.yaml` (`/api/v1/source`, `H1`), `market-data.openapi.yaml`,
`ws-protocol.md`, `docs/design-i3.md` ("strategy-management", "gateway").

## Deliverables

1. `strategy-management`: `KNOWN_STRATEGY_IDS`, readiness failure for an
   unknown `DEFAULT_STRATEGY_ID`, `SERVED_INSTRUMENTS` from the stack
   instrument; tests.
2. `gateway`: `GET /api/v1/source` proxy with session check, correlation id and
   502 mapping; `H1` and non-`EURUSD` instruments accepted in REST, WebSocket
   subscriptions and relays (remove hard-coded lists); tests with stubs.

## Verification

- `make test` and `make lint` exit 0 in both services.
- Contract tests of both services pass against the 1.2.0 set.
