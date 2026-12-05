# strategy-outcomes

PHP 8.4 / Symfony 7 service (`docs/design.md`, "strategy-outcomes"): stores every strategy event of
`strategy.events.v1` exactly once in its own PostgreSQL database and serves the events of a run
(`contracts/openapi/strategy-outcomes.openapi.yaml`). One image, two containers:

| Container | Command | Does |
| --- | --- | --- |
| `strategy-outcomes` | `http` | FrankenPHP: `GET /api/v1/runs/{run_id}/events`, `/health/*`, `/metrics` |
| `strategy-outcomes-worker` | `worker` | Kafka consumer (group `strategy-outcomes`), same database; own health and metrics port 8080 |

Both containers apply the pending migrations (`migrations/*.sql`, advisory lock) before they start.

## Layers (`src/`)

- `Domain`: `StrategyEvent` and its value objects, `EventPage`. No imports outside the namespace and PHP's core
  (checked by `dev/check-domain.sh`).
- `Application`: use cases `StoreEvent`, `ListRunEvents`, the consume loop `ConsumeStrategyEvents`, the message parser,
  and the ports (`EventRepository`, `EventStream`, `Clock`, `ConsumerMetrics`, ...).
- `Adapters`: DBAL repository and migrations, ext-rdkafka consumer, Monolog JSON formatter, Prometheus metrics, settings.
- `Entrypoints`: Symfony kernel (composition root), HTTP controllers and subscribers, the worker command and its server.

## Behaviour worth knowing

- The key of an event is `event_id`; `(run_id, sequence)` is unique too. `INSERT ... ON CONFLICT DO NOTHING` covers both,
  so a redelivery never fails.
- `details` is kept as received, unknown fields included (`jsonb`). Integers beyond 64 bits arrive as strings.
- The offset is committed after the database write. A database outage pauses consumption on the same message and
  retries with a doubling delay (1 s to 15 s); it never skips. A message that violates the contract is logged
  (topic, partition, offset, reason; never the payload) and skipped.
- Metrics: `events_stored_total`, `events_duplicate_total`, `consumer_lag_messages` (worker), `http_requests_total`,
  `http_request_duration_seconds`, runtime defaults. The HTTP container keeps its metrics in APCu, the worker in memory.

## Configuration

`SERVICE_NAME`, `LOG_LEVEL`, `DATABASE_HOST`, `DATABASE_PORT` (5432), `DATABASE_NAME`, `DATABASE_USER`,
`DATABASE_PASSWORD_FILE`; worker: `KAFKA_BOOTSTRAP`, `KAFKA_USERNAME`, `KAFKA_PASSWORD_FILE`, `KAFKA_TOPIC`
(`strategy.events.v1`), `KAFKA_GROUP_ID` (`strategy-outcomes`), `HTTP_PORT` (8080); `METRICS_STORAGE` (`apcu` or `memory`).

## Toolchain convention

- `composer.json` / `composer.lock`: runtime and dev dependencies, locked.
- `Dockerfile` target `dev` (`docker build -f services/strategy-outcomes/Dockerfile --target dev services/strategy-outcomes`):
  toolchain image on the stage `base` it shares with the runtime image (target `prod`); it holds the locked
  vendor directory, `dev/prepare.sh` copies it into `/work/vendor` (git-ignored) without network access.
- `make lint-strategy-outcomes`: PHP-CS-Fixer, PHPStan level 8 with the Symfony, Doctrine and PHPUnit extensions,
  domain isolation check.
- `make test-strategy-outcomes`: PHPUnit suite `unit` (no database, no broker). The contract files are mounted at
  `/contracts` and used to validate every response and message.
- `make integration-strategy-outcomes`: suite `integration` against the compose PostgreSQL and Kafka with the real
  service accounts (secret files mounted at `/run/secrets`); needs `make up`.
