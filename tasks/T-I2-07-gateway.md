# T-I2-07 gateway: sessions, runs, events

Complexity: standard
Depends on: T-I2-01
Can run in parallel with: T-I2-02 .. T-I2-06, T-I2-08

## Goal

The gateway requires a session for everything except login and logout,
proxies runs and stored events, pushes run states over WebSocket, and closes
change request CR-T-I1-08-1 with the new error codes.

## Allowed paths

`services/gateway/**`, the `gateway` entry of `deploy/compose.yaml`,
`deploy/.env.example` (gateway variables only).

## Contracts

`openapi/gateway.openapi.yaml`, `ws-message.schema.json`, `ws-protocol.md`
(session, `runs` channel, close codes), `run-message.schema.json`,
`error.schema.json`, `streams.md` (gateway consumer groups).

## Deliverables

1. `session` module of `docs/design.md` with unit tests: login success and
   failure, unknown user costs one verification, idle timeout refreshed by
   REST requests and by open WebSocket connections, expiry counted from the
   last closed connection, logout idempotent, cookie attributes, audit lines (`login`,
   `login_failed`, `logout`, `session_expired`) without secrets.
2. `SessionAccessPolicy` replacing `AllowAll`; 401/403 problem bodies; the
   WebSocket handshake refusal with a problem body; periodic session check and
   close code 4401; logout closes the session's connections.
3. `runs` and `outcomes` proxy modules with correlation ids, 502 mapping and
   pass-through of upstream problem bodies.
4. `runs` WebSocket channel from `strategy.runs.v1`.
5. `/metrics` with the metrics of `docs/design.md`.
6. Integration test with Redis and Kafka from compose and stub HTTP upstreams
   bound to the OpenAPI documents.

## Verification

- `make test` and `make lint` exit 0.
- `make up` brings `gateway` to healthy.
- From inside the network: every `/api` path without a cookie -> 401; login
  with the test account -> 200 and cookie; `GET /api/v1/candles` with it -> 200.
- The integration test passes; every response and frame validates.
- Container memory after 5 minutes is below 192 MiB.
