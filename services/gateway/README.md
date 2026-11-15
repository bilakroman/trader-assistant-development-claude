# gateway

TypeScript, Node.js, NestJS on Express: REST proxy of candle history and WebSocket fan-out
(`docs/design.md`). Layers: `src/domain`, `src/application`, `src/adapters`, `src/entrypoints`.
Implemented by task T-I1-04.

- `GET /api/v1/candles`: validates the query (`CandleQuery`), forwards it to `MARKET_DATA_URL` with
  `X-Correlation-Id`, returns the upstream body unchanged; failure or timeout (5 s) is 502
  `UPSTREAM_UNAVAILABLE`, `retryable: true`.
- `/ws`: `contracts/ws-protocol.md`; Kafka consumers `gateway-candles-<instance_id>` and
  `gateway-events-<instance_id>` (latest, commit after processing); bounded outgoing buffer per connection
  (`WS_OUT_BUFFER`), close code 1013 on overflow. The WebSocket server is `ws` attached to the HTTP server
  with a handshake that calls the `AccessPolicy` (`AllowAll`), as the REST guard does.
- `/health/live`, `/health/ready` (consumers connected and market-data reachable).
- Configuration: `KAFKA_BOOTSTRAP`, `LOG_LEVEL`, `MARKET_DATA_URL`, `WS_OUT_BUFFER`; the container listens on 8080.
- `Dockerfile`: multi-stage runtime image (production dependencies only, non-root uid 10001).

## Toolchain convention

- `package.json` / `package-lock.json`: dependencies and the lock; Node 22 (`node:22.23.5-bookworm-slim`).
  Add dependencies with `npm install --save-exact` so that the lock stays authoritative.
- `dev/Dockerfile`: toolchain image (`npm ci` into `/node_modules`); the Makefile builds it with this
  directory as context and mounts the directory at `/work`.
- `make lint-gateway` runs `dev/lint.sh`: strict `tsc --noEmit`, ESLint (`typescript-eslint`
  strict type-checked, no `any`, no non-null assertions), Prettier `--check`.
- `make test-gateway` runs `dev/test.sh`: Jest unit tests (`test/unit/`, `src/**/*.test.ts`), no broker.
- `make integration-gateway` runs `dev/integration.sh`: Jest with `jest.integration.config.mjs`
  (`test/integration/`) attached to the compose network with `KAFKA_BOOTSTRAP=kafka:9092`; needs `make up` first.
- The integration test starts the gateway in-process against the broker, with a stub market-data HTTP server and stub
  Kafka producers, and validates frames and bodies against the schemas in `/contracts/schemas` (read-only mount).
