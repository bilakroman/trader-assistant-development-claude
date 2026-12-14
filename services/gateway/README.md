# gateway

TypeScript, Node.js, NestJS on Express: sessions, REST proxies of market-data, strategy-management and
strategy-outcomes, and WebSocket fan-out (`docs/design.md`). Layers: `src/domain`, `src/application`,
`src/adapters`, `src/entrypoints`. Iteration 1 by T-I1-04, iteration 2 (sessions, runs, outcomes, runs channel,
metrics) by T-I2-07.

- Sessions (`gateway.openapi.yaml`): `POST /api/v1/session` checks the credentials against `APP_ACCOUNT_FILE`
  (one line `<user>:<Argon2id hash>`; an unknown user name costs one verification against a decoy hash), creates
  a session in Redis under `session:<sha256 of the id>` (ACL user `gateway`, TTL = `SESSION_IDLE_TIMEOUT_SECONDS`)
  and sets the cookie `ta_session` (id and HMAC-SHA256 under `SESSION_SIGNING_KEY_FILE`; `HttpOnly`,
  `SameSite=Strict`, `Path=/`, no `Max-Age`, not `Secure` in iteration 2). `GET` shows it, `DELETE` ends it
  (idempotent, closes the session's WebSocket connections). Audit lines (`audit: true`, `action` = `login`,
  `login_failed`, `logout`, `session_expired`, `username`) never carry a password, a session id or the reason a
  login failed.
- Access: `SessionAccessPolicy` (401 `UNAUTHORIZED` without a valid session, 403 `FORBIDDEN` for a session of a
  user the account file no longer holds) is asked by the REST guard and by the WebSocket handshake; a refused
  handshake is an HTTP answer with a problem body. Every REST request restarts the idle timeout. While a session
  has an open connection the periodic check (every 60 s, or a third of the idle timeout when that is shorter)
  restarts it as well; when the last connection closes it is restarted once more. A session that ended in Redis
  has its connections closed with code 4401 at the next check.
- Proxies: `GET /api/v1/candles`, `GET /api/v1/source`, `POST /api/v1/source/pause`,
  `POST /api/v1/source/resume` (market-data), `POST /api/v1/runs`, `GET /api/v1/runs/latest`,
  `GET /api/v1/runs/{id}`, `POST /api/v1/runs/{id}/stop` (strategy-management),
  `GET /api/v1/runs/{id}/events` (strategy-outcomes). Input is validated at the gateway, `X-Correlation-Id` is
  forwarded, a 2xx answer and a 4xx `application/problem+json` body of the upstream are returned unchanged; a
  failure, a timeout (5 s), a 5xx answer, an upstream 401/403 or a 4xx without a problem body is 502
  `UPSTREAM_UNAVAILABLE`, `retryable: true`.
- `/ws`: `contracts/ws-protocol.md`; Kafka consumers `gateway-candles-<instance_id>`,
  `gateway-events-<instance_id>` and `gateway-runs-<instance_id>` (latest, commit after processing); the `runs`
  channel drops an older or repeated `state_version` per run; bounded outgoing buffer per connection
  (`WS_OUT_BUFFER`), close code 1013 on overflow.
- `/health/live`, `/health/ready` (the three Kafka consumers connected and Redis reachable; the upstream services
  are not part of readiness), `/metrics` (runtime defaults, `http_requests_total`,
  `http_request_duration_seconds`, `ws_connections`, `ws_messages_sent_total{type}`, `ws_buffer_overflow_total`,
  `login_attempts_total{result}`).
- Configuration: `KAFKA_BOOTSTRAP`, `KAFKA_USERNAME`, `KAFKA_PASSWORD_FILE`, `REDIS_HOST`, `REDIS_USERNAME`,
  `REDIS_PASSWORD_FILE`, `APP_ACCOUNT_FILE`, `SESSION_SIGNING_KEY_FILE`, `SESSION_IDLE_TIMEOUT_SECONDS`,
  `MARKET_DATA_URL`, `STRATEGY_MANAGEMENT_URL`, `STRATEGY_OUTCOMES_URL`, `WS_OUT_BUFFER`, `LOG_LEVEL`; the
  account, signing key and Redis password are required files; the container listens on 8080.
- `Dockerfile`: multi-stage runtime image (production dependencies only, non-root uid 10001).

## Toolchain convention

- `package.json` / `package-lock.json`: dependencies and the lock; Node 22 (`node:22.23.5-bookworm-slim`).
  Add dependencies with `npm install --save-exact` so that the lock stays authoritative.
- `Dockerfile`, target `dev`: toolchain image (`npm ci` into `/node_modules`); the Makefile builds it with this
  directory as context and mounts the directory at `/work`.
- `make lint-gateway` runs `dev/lint.sh`: strict `tsc --noEmit`, ESLint (`typescript-eslint`
  strict type-checked, no `any`, no non-null assertions), Prettier `--check`.
- `make test-gateway` runs `dev/test.sh`: Jest unit tests (`test/unit/`, `src/**/*.test.ts`), no broker.
- `make integration-gateway` runs `dev/integration.sh`: Jest with `jest.integration.config.mjs`
  (`test/integration/`) attached to the compose network with `KAFKA_BOOTSTRAP=kafka:9092` and the secret files
  mounted at `/run/secrets`; needs `kafka`, `kafka-init` and `redis` of the stack (`make up`).
- The integration test starts the gateway in-process against the broker and Redis of the stack, with stub HTTP
  upstreams that accept only requests and send only answers described by the OpenAPI documents of
  `/contracts/openapi`, and stub Kafka producers that use the accounts of the real producers. Every gateway response
  is validated against `gateway.openapi.yaml` and every frame against `ws-message.schema.json`.
