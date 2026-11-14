# gateway

TypeScript, Node.js, NestJS on Express: REST proxy of candle history and WebSocket fan-out
(`docs/design.md`). Layers: `src/domain`, `src/application`, `src/adapters`, `src/entrypoints`.
Implemented by task T-I1-04; this directory currently holds the toolchain and the Kafka client
smoke test (`test/integration/`, `@confluentinc/kafka-javascript`).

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
- The runtime `Dockerfile` of the service is written by T-I1-04.
