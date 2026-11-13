# T-I1-04 gateway service

Complexity: standard
Depends on: T-I1-01
Can run in parallel with: T-I1-02, T-I1-03, T-I1-05

## Goal

The `gateway` service of `docs/design.md`: REST proxy of candle history,
WebSocket fan-out of candles and strategy events, access guard port.

## Allowed paths

`services/gateway/**`, the `gateway` entry of `deploy/compose.yaml`,
`deploy/.env.example` (gateway variables only).

## Contracts

`contracts/openapi/gateway.openapi.yaml`, `contracts/schemas/ws-message.schema.json`,
`contracts/ws-protocol.md`, `contracts/streams.md`, `error.schema.json`.

## Deliverables

1. `candles` module: query validation, forwarding with correlation id,
   error mapping (upstream failure to 502 `UPSTREAM_UNAVAILABLE`).
2. `realtime` module: subscription registry, Kafka consumers with the group
   ids of `contracts/streams.md`, fan-out by subscription, bounded outgoing
   buffer, `error` frames for invalid input.
3. `access` module: `AccessPolicy` port, `AllowAll` implementation, used by the
   REST guard and the WebSocket handshake.
4. Health endpoints.
5. Dockerfile: multi-stage, non-root, pinned base, locked dependencies,
   production dependencies only in the final image.
6. Tests: unit tests for validation, mapping and the subscription registry;
   an integration test with a **stub market-data HTTP server** and **stub Kafka
   producers** covering: subscribe then receive candle and event frames valid
   against the schema, unsubscribe stops the flow, messages published before
   the subscription are not delivered, NC-I1-01, NC-I1-02, NC-I1-04.

## Verification

- `make test` and `make lint` exit 0.
- The integration test passes without `market-data` and `strategy-execution`
  running.
- Container memory after 2 minutes idle is below 256 MiB.
