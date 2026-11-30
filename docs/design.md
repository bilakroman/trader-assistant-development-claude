# Design, iteration 2

Goes to `/docs/design.md` of the development repository, replacing the
iteration 1 version. Protected.

Iteration 2 starts from the code of iteration 1 on `main` of the development
repository. It extends that code: everything in the iteration 1 design that
this file does not change still holds, including the four layers, the
boundary check, the Makefile targets and the container rules.

## Repository layout

New and changed entries only:

```
/deploy/
  compose.yaml              all containers, limits, health checks, secrets, start order
  .env.example              safe default configuration
  secrets/                  real secret files (git-ignored); *.example templates committed
  kafka/                    create-topics-and-acls.sh, SCRAM account setup
  postgres/init/            creates one database and one account per service
  rabbitmq/                 rabbitmq.conf, definitions applied by rabbitmq-init
  observability/
    prometheus/             prometheus.yml (static scrape targets)
    loki/                   loki.yaml
    alloy/                  config.alloy (GELF receiver -> Loki)
    grafana/                provisioning: datasources, dashboards (JSON)
/services/
  strategy-management/      PHP 8.4, Symfony 7 LTS (new)
  strategy-outcomes/        PHP 8.4, Symfony 7 LTS (new)
/tools/
  secrets/                  generate missing secrets; set the account password
```

## Makefile targets

Iteration 1 targets keep their meaning. New or changed:

| Target | Does |
| --- | --- |
| `make secrets` | Creates every missing file in `deploy/secrets/` with a random value (32 bytes, URL-safe). Never overwrites an existing file. Run once before the first `make up` |
| `make set-password` | Asks for a user name and a password (hidden input, twice), writes `deploy/secrets/app_account` with the user name and an Argon2id hash. Runs in a container; the password never reaches a file, an argument list or a log |
| `make up` | As before; fails with a clear message when a secret file or the account file is missing. Returns when all containers are ready or fails after 300 s |
| `make compose-check` | Renders `docker compose config` and checks: every long-running service has memory and CPU limits equal to the containers table, a health check, `no-new-privileges`, non-root user, the right networks; only the ports listed in the containers table are published, and only on `127.0.0.1`; no Docker socket mount |
| `make admin-info` | Prints the administrator endpoints, user names and password file paths (never passwords) |
| `make admin-tools-up`, `make admin-tools-down` | Start and stop the optional `admin-tools` profile (Kafka UI) |
| `make audit` | Vulnerability scan of every lock file: `govulncheck`, `pip-audit`, `npm audit --omit=dev`, `composer audit`. Fails on high or critical findings in runtime dependencies |
| `make acceptance` | Runs `/tests/acceptance` against a running stack. Does not include `make lint` (CI and the task gates run it) |

`make lint`, `make test` and `make audit` run in CI on every pull request
(D-030 of the documentation repository).

## Containers

| Container | Image base | Memory limit | CPU limit | Published port | Ready when |
| --- | --- | --- | --- | --- | --- |
| `kafka` | `apache/kafka`, pinned | 640 MiB, heap 256 MiB | 1.0 | `127.0.0.1:9094` (admin) | broker answers an authenticated metadata request |
| `kafka-init` | same | 256 MiB | 0.5 | none | one-shot: topics, SCRAM accounts and ACLs exist, then exits 0 |
| `postgres` | `postgres`, alpine, pinned (17) | 320 MiB, `shared_buffers` 64 MB | 0.5 | `127.0.0.1:5432` (admin) | `pg_isready` and the service databases exist |
| `rabbitmq` | `rabbitmq`, management, alpine, pinned (4.x) | 320 MiB, `vm_memory_high_watermark.absolute` 200 MiB | 0.5 | `127.0.0.1:15672` (admin UI) | `rabbitmq-diagnostics check_port_connectivity` |
| `rabbitmq-init` | `rabbitmq` image or a pinned `curl` image | 64 MiB | 0.25 | none | one-shot: vhost, accounts, exchanges, queues, bindings exist; `guest` removed; exits 0 |
| `redis` | `redis`, alpine, pinned (7.4) | 64 MiB, `maxmemory` 32 MB, `noeviction` | 0.25 | `127.0.0.1:6379` (admin) | `redis-cli ping` with password |
| `market-data` | as iteration 1 | 96 MiB | 0.5 | none | database and migrations ready, initial history exists, producer connected |
| `strategy-execution` | as iteration 1 | 384 MiB | 1.0 | none | command consumer connected, Kafka reachable |
| `strategy-management` | FrankenPHP or `php:8.4-fpm` + server, pinned | 160 MiB | 0.5 | none | database reachable, migrations applied |
| `strategy-management-worker` | same image, worker command | 96 MiB | 0.25 | none | outbox relay and status consumer running |
| `strategy-outcomes` | same approach as management | 160 MiB | 0.5 | none | database reachable, migrations applied |
| `strategy-outcomes-worker` | same image, worker command | 96 MiB | 0.25 | none | Kafka consumer connected |
| `gateway` | as iteration 1 | 192 MiB | 0.5 | none | Kafka consumers connected, Redis reachable |
| `web` | as iteration 1 | 48 MiB | 0.25 | `127.0.0.1:8080` | nginx answers |
| `prometheus` | `prom/prometheus`, pinned | 192 MiB, retention 7 days | 0.5 | `127.0.0.1:9090` (admin UI) | `/-/ready` |
| `loki` | `grafana/loki`, pinned | 192 MiB, retention 7 days | 0.5 | none | `/ready` |
| `alloy` | `grafana/alloy`, pinned | 128 MiB | 0.25 | `127.0.0.1:12201/udp` (GELF, for the Docker daemon) | `/-/ready` |
| `grafana` | `grafana/grafana`, pinned | 192 MiB | 0.5 | `127.0.0.1:3000` | `/api/health` |

Sum of memory limits of the 16 long-running containers: 3280 MiB (budget about
4000 MiB with the agent running). The two one-shot containers have exited
before the stack is ready.

Start order, each step waiting for the health check (or successful exit) of
its dependencies:

1. `loki` -> `alloy`; `prometheus`; `postgres`; `redis`; `kafka` -> `kafka-init`;
   `rabbitmq` -> `rabbitmq-init`. Start these in two or three waves, not all at
   once: simultaneous start of all infrastructure overloads two cores.
2. `market-data` (postgres, kafka-init).
3. `strategy-outcomes`, `strategy-outcomes-worker` (postgres, kafka-init).
4. `strategy-management`, `strategy-management-worker` (postgres, rabbitmq-init, kafka-init).
5. `strategy-execution` (kafka-init, rabbitmq-init, market-data).
6. `gateway` (redis, kafka-init, market-data).
7. `web` (gateway); `grafana` (prometheus, loki).

Networks: `backend` (all application services and infrastructure),
`frontend` (`web`, `gateway`), `observability` (`prometheus`, `loki`, `alloy`,
`grafana`, and every service Prometheus scrapes). `web` is not on `backend`.

Logging: every service uses the Docker `gelf` logging driver to
`udp://127.0.0.1:12201` with tag `{{.Name}}`. Docker keeps a local copy, so
`docker compose logs` still works. Alloy receives GELF and forwards to Loki
with labels `service` (container name) and `level` (from the JSON line).
Neither Alloy nor any other container mounts the Docker socket or host log
directories. If GELF does not work with the pinned versions, the `syslog`
driver with Alloy's syslog receiver is the allowed substitute; record it.

Volumes: `kafka-data`, `postgres-data`, `rabbitmq-data`, `prometheus-data`,
`loki-data`, `grafana-data`. `make clean` removes them. Redis keeps no
persistent data: sessions are lost on restart by design.

## Administrator access to infrastructure

Owner decision D-045 of the documentation repository: the administrator can
reach the infrastructure components (not the application services) from the
laptop itself. Every endpoint is published on `127.0.0.1` only, every one
needs the account `admin` and its password from a secret file.

| Component | Endpoint | Kind | Password file |
| --- | --- | --- | --- |
| Grafana (dashboards, Loki logs through Explore) | `http://127.0.0.1:3000` | web interface | `grafana_admin_password` |
| RabbitMQ management | `http://127.0.0.1:15672` | web interface | `rabbitmq_admin_password` |
| Prometheus | `http://127.0.0.1:9090` | web interface, basic auth | `prometheus_admin_password` |
| Kafka UI (optional profile `admin-tools`) | `http://127.0.0.1:8081` | web interface, login form | `kafka_ui_admin_password` |
| PostgreSQL | `127.0.0.1:5432` | database clients (psql, DBeaver) | `postgres_admin_password` |
| Redis | `127.0.0.1:6379` | `redis-cli`, desktop clients | `redis_admin_password` |
| Kafka | `127.0.0.1:9094`, SASL_PLAINTEXT, SCRAM-SHA-512 | Kafka clients (kcat, Offset Explorer) | `kafka_admin_password` |

Rules:
- `admin` is a separate account with full rights on its component. No
  application service uses it. `kafka-init` and `rabbitmq-init` use it to
  create the topology.
- PostgreSQL: `admin` is the cluster superuser (`POSTGRES_USER=admin`).
  Redis: ACL users `admin` (all commands) and `gateway` (keys with the
  prefix `session:` only; sessions are stored as `session:<sha256>`); the default user is
  disabled. Kafka: `admin` is the only super user for clients; the exception is
  `ANONYMOUS`, a second super user on the internal broker and controller listeners that
  are reachable only inside the Kafka container (the broker cannot reach its controller
  without it; CR-T-I2-11-1, to be replaced by account login in the MVP);
  the external listener is advertised as `127.0.0.1:9094` and has the same
  SCRAM and ACL rules as the internal one. Prometheus: basic auth from a web
  configuration file with a bcrypt hash, generated by `make secrets` into
  `deploy/secrets/prometheus_web.yml`; Grafana's datasource uses the same
  account.
- Kafka UI (`kafbat/kafka-ui`, pinned, 320 MiB, 0.5 CPU) is not part of the
  default stack and not of the memory budget: `make admin-tools-up` starts it,
  `make admin-tools-down` stops it. Its login password comes from its secret
  file.
- Loki has no own interface: its logs are read in Grafana. Alloy's debug
  interface is not published.
- `make admin-info` prints this table with the actual ports and user names and
  the path of each password file. It never prints a password.

## Secrets

Files in `deploy/secrets/`, mounted as Compose secrets. Variables named
`*_FILE` point at `/run/secrets/<name>`.

| Secret file | Used by | Created by |
| --- | --- | --- |
| `app_account` | gateway | `make set-password` (owner) |
| `session_signing_key` | gateway | `make secrets` |
| `postgres_admin_password` | postgres, postgres init; the administrator | `make secrets` |
| `db_market_data_password`, `db_strategy_management_password`, `db_strategy_outcomes_password` | the service and postgres init | `make secrets` |
| `kafka_<service>_password` for each Kafka service account of `streams.md`; `kafka_admin_password` | the service and kafka-init; the administrator | `make secrets` |
| `rabbitmq_admin_password`, `rabbitmq_strategy_management_password`, `rabbitmq_strategy_execution_password` | rabbitmq-init and the services; the administrator | `make secrets` |
| `redis_admin_password`, `redis_gateway_password` | redis; gateway; the administrator | `make secrets` |
| `prometheus_admin_password`, `prometheus_web.yml` (bcrypt hash of it) | prometheus, grafana; the administrator | `make secrets` |
| `kafka_ui_admin_password` | kafka-ui; the administrator | `make secrets` |
| `grafana_admin_password` | grafana; the administrator | `make secrets` |

`app_account` format: one line `<username>:<argon2id hash in PHC string
format>`, Argon2id with memory 19 MiB, 2 iterations, parallelism 1 (OWASP
minimum).

## Configuration

Iteration 1 variables keep their meaning. Changed defaults and new variables
(defaults in `deploy/.env.example`):

| Variable | Service | Default | Meaning |
| --- | --- | --- | --- |
| `GENERATOR_HISTORY_CANDLES` | market-data | `4500` | M1 candles generated when the store is empty (300 M15) |
| `GENERATOR_START_TIME` | market-data | `2026-01-05T00:00:00Z` | Must be aligned to 15 minutes |
| `MARKET_TIMEFRAMES` | market-data | `M1,M5,M15` | Timeframes served; M1 is always generated |
| `DATABASE_HOST`, `DATABASE_NAME`, `DATABASE_USER`, `DATABASE_PASSWORD_FILE` | market-data, strategy-management, strategy-outcomes | per service | Own database |
| `KAFKA_USERNAME`, `KAFKA_PASSWORD_FILE` | every Kafka client | per service | SCRAM account |
| `RABBITMQ_URL_HOST`, `RABBITMQ_USERNAME`, `RABBITMQ_PASSWORD_FILE` | strategy-management(-worker), strategy-execution | per service | AMQP account, vhost `trader` |
| `RUN_START_TIMEOUT_SECONDS` | strategy-management-worker | `60` | Start confirmation timeout |
| `DEFAULT_STRATEGY_ID` | strategy-management | `every-fifth-candle` | Strategy started by `POST /api/v1/runs` |
| `DEFAULT_STRATEGY_TIMEFRAME` | strategy-management | `M5` | Timeframe of every run started by `POST /api/v1/runs` (D-047) |
| `SERVED_INSTRUMENTS` | strategy-management | `EURUSD` | Instruments a run may be started on |
| `MAX_LIVE_RUNS` | strategy-execution | `1` | Capacity safety net |
| `STRATEGY_OUTCOMES_URL`, `STRATEGY_MANAGEMENT_URL` | gateway | `http://strategy-outcomes:8080`, `http://strategy-management:8080` | Internal APIs |
| `REDIS_HOST`, `REDIS_USERNAME`, `REDIS_PASSWORD_FILE` | gateway | `redis`, `gateway`, - | Session store, ACL user `gateway` |
| `SESSION_IDLE_TIMEOUT_SECONDS` | gateway | `7200` | Owner decision D-038; acceptance tests lower it |
| `APP_ACCOUNT_FILE`, `SESSION_SIGNING_KEY_FILE` | gateway | - | Account and cookie signing key |
| `GF_SECURITY_ADMIN_PASSWORD__FILE` | grafana | - | Admin password; anonymous access disabled |

`STRATEGY_ID`, `STRATEGY_INSTRUMENT`, `STRATEGY_TIMEFRAME` of iteration 1 are
removed: runs come from commands.

## market-data (Go)

Recommended in addition: `pgx` v5 with `pgxpool`; migrations embedded in the
binary and applied at start (for example `golang-migrate` or a small
versioned runner in `adapters/`).

Domain additions:
- `Aggregator`: a class that, given the M1 versions of one higher-timeframe
  interval, yields the aggregated candle version (rules of `streams.md`). Pure,
  no I/O.
- `Timeframe` value object with its duration and alignment check.

Ports: `CandleStore` gains `LastIndex()` / `MaxSequence(key)` style queries
(names are the implementer's) and stores M1, M5 and M15. Adapters:
`PostgresCandleStore` replaces `MemoryCandleStore` (keep the memory store for
unit tests of the application layer).

Storage: one row per candle identity holding its latest version
(`instrument`, `timeframe`, `open_time`, OHLC as `numeric`, `is_closed`,
`source`, `sequence`), primary key on the identity; an upsert only replaces a
row with a higher `sequence`.

Behaviour:
1. Empty store at start: generate `GENERATOR_HISTORY_CANDLES` closed M1
   candles and their aggregates, store them in batches, publish nothing.
2. Non-empty store at start: continue from the candle after the last closed
   M1 candle; the candle that was in progress is generated again from its
   first version. `sequence` of every key continues from the stored maximum.
3. Every live M1 version is stored, then published, then aggregated; each
   resulting M5 and M15 version is stored, then published.
4. `GET /api/v1/candles` reads from the store. Unknown instrument or a
   timeframe not in `MARKET_TIMEFRAMES`: 404 `NOT_FOUND`.
5. Metrics: `candles_published_total{timeframe}`, `candle_store_errors_total`,
   `last_closed_candle_age_seconds`.

## strategy-execution (Python)

Recommended in addition: `pika` for AMQP (in the supervisor process).

Changes:
- The supervisor no longer starts a run by itself. `CommandConsumer`
  (entrypoint) receives `run.start` and `run.stop`, translates them to the
  application use cases `StartRun` and `StopRun`.
- `RunLauncher` (existing port) gains stop and liveness reporting;
  `ProcessRunLauncher` keeps one OS process per run and enforces
  `MAX_LIVE_RUNS`.
- New port `StatusReporter` with adapter `AmqpStatusReporter`: publishes
  `run.status` and, at start, `executor.started`.
- Processed `command_id`s are remembered in memory for the process lifetime:
  after a restart there are no runs, so repeated commands are answered from
  the run registry (`stopped` for an unknown run).
- The run process is the iteration 1 run process: same strategy interface,
  same candle source (now for the run's timeframe), same event identifiers.
- SIGTERM: stop all runs, report each `stopped` with reason `shutdown`, then
  exit within 10 s.
- A run process that exits without a stop command is reported `failed`
  (`process_exited`); the supervisor stays ready.
- Readiness no longer depends on a run being alive.
- Metrics: `runs_active`, `run_commands_total{type,result}`,
  `strategy_events_published_total`.

## strategy-management (PHP, Symfony) - new

Recommended: PHP 8.4, Symfony 7 LTS, Doctrine ORM and Migrations, Symfony
Messenger with the Doctrine transport as the outbox and the AMQP transport
(`ext-amqp`) for RabbitMQ, `ext-rdkafka` for Kafka, FrankenPHP (or php-fpm
with a minimal server in one process) for HTTP, Monolog with a JSON formatter.

Layers as everywhere: `src/Domain`, `src/Application`, `src/Adapters`,
`src/Entrypoints`. Symfony configuration, controllers and console commands are
entrypoints; Doctrine mappings live in adapters (XML or PHP mapping files,
not attributes on domain classes).

Domain:
- `Run` aggregate: identity, strategy, instrument, timeframe, mode, state,
  state reason, state version, timestamps. Methods for each transition of the
  table in `commands.md`; an illegal transition raises a domain error. Every
  transition records a domain event `RunStateChanged`.
- `RunState` value object with `isActive()`.

Application:
- Use cases `StartRun`, `StopRun`, `GetLatestRun`, `GetRun`,
  `ApplyExecutorStatus`, `HandleExecutorStarted`, `ExpireStartingRuns`.
- Ports: `RunRepository`, `Outbox` (records outgoing messages in the current
  transaction), `Clock`, `IdGenerator`, `TransactionManager`.

Adapters: Doctrine repository; outbox via Messenger Doctrine transport (or an
own outbox table) - the messages for `run.commands` and `strategy.runs.v1` are
recorded in the same transaction as the state change.

Entrypoints:
- HTTP controllers of `strategy-management.openapi.yaml` (container
  `strategy-management`).
- Worker (container `strategy-management-worker`, one long-running console
  command): relays the outbox in commit order to RabbitMQ (publisher confirms)
  and Kafka, consumes `strategy-management.status`, and every 5 s runs
  `ExpireStartingRuns`. It exposes health and metrics on its own port.

Database rule: a partial unique index guarantees at most one active run.
Metrics: `runs_started_total`, `run_state_changes_total{state}`,
`outbox_pending_messages`.

## strategy-outcomes (PHP, Symfony) - new

Recommended: the same stack as `strategy-management` minus Messenger and AMQP;
`ext-rdkafka` for the consumer; Doctrine DBAL is enough for storage.

Domain: `StrategyEvent` entity (immutable once stored), `EventPage`.
Application: `StoreEvent` (idempotent by `event_id`), `ListRunEvents`.
Ports: `EventRepository`, `Clock`.

Entrypoints:
- HTTP controller of `strategy-outcomes.openapi.yaml` (container
  `strategy-outcomes`).
- Worker (container `strategy-outcomes-worker`): consumes
  `strategy.events.v1` in group `strategy-outcomes`, validates, stores with
  `INSERT ... ON CONFLICT (event_id) DO NOTHING`, commits the offset after the
  write. A database outage pauses consumption and retries; it never skips.

Storage: one table, primary key `event_id`, unique `(run_id, sequence)`,
`details` as `jsonb` preserved as received.
Metrics: `events_stored_total`, `events_duplicate_total`,
`consumer_lag_messages`.

## gateway (TypeScript, Node.js, NestJS on Express)

Recommended in addition: `ioredis`, `argon2` (Node binding), `cookie`.
Iteration 1 used plain `ws` on Nest's HTTP server; keep it.

Changes:
- `access` module: `SessionAccessPolicy` replaces `AllowAll` as the
  `AccessPolicy` implementation. Controllers and the WebSocket handshake are
  unchanged: they already call the policy.
- `session` module: use cases `Login`, `Logout`, `GetSession`; ports
  `AccountStore` (file adapter reading `APP_ACCOUNT_FILE` at start),
  `PasswordVerifier` (Argon2id), `SessionStore` (Redis adapter), `AuditLog`.
  Session id: 32 random bytes, stored in Redis under its SHA-256 with TTL =
  idle timeout, refreshed by every authenticated REST request and, for a
  session with an open WebSocket connection, at every periodic check (an
  open page keeps the session alive, D-043). Cookie
  `ta_session`: the session id signed with `session_signing_key`, `HttpOnly`,
  `SameSite=Strict`, `Path=/`, no `Max-Age`. Not `Secure` in iteration 2
  (plain HTTP on 127.0.0.1); HTTPS and `Secure` come in MVP.
- Password check runs in constant time relative to the user name: an unknown
  user name still costs one Argon2id verification.
- `runs` and `outcomes` modules: REST proxies to the internal APIs, with the
  correlation id; upstream failure -> 502 `UPSTREAM_UNAVAILABLE`,
  `retryable: true`; upstream 4xx problem bodies are passed through.
- `realtime` module: the `runs` channel from `strategy.runs.v1`; session
  binding of connections; periodic session check (60 s); close code 4401.
- Problem codes: 401 `UNAUTHORIZED`, 403 `FORBIDDEN` (closes change request
  CR-T-I1-08-1). An existing session gets 403 when its user is no longer in the account
  file. Readiness `checks` keys: `kafka_consumers`, `redis`. Sessions created before a
  `gateway` restart expire without an audit line `session_expired`; whether to audit them
  is decided in the MVP (CR-T-I2-07-1).
- Metrics: `ws_connections`, `ws_messages_sent_total{type}`,
  `ws_buffer_overflow_total`, `login_attempts_total{result}`.

## web (TypeScript, React)

Changes:
- Login screen; on `401` or close code `4401` the application returns to it.
  A logout button.
- Timeframe switcher M1, M5, M15 (default M1). Switching follows the loading
  order of `ws-protocol.md`.
- Run panel: state of the latest run (`starting`, `running`, `stopping`,
  `stopped`, `failed` with reason), "Start" enabled only without an active
  run, "Stop" enabled only for an active run. "Start" sends the chart's
  instrument only; the run timeframe is the strategy's (`M5`), independent of
  the chart (D-047).
- Markers per `ws-protocol.md`, "Which markers are drawn": the latest run's
  markers on every timeframe, placed on the candle containing `event_time`;
  several markers on one candle stacked, each with its own label. Placement is
  a method of a domain class (for example `MarkerLayout`), not of a UI
  component.
- Reconnection and data-unavailable state per `ws-protocol.md`; the connection
  indicator has three states.
- New `domain/` classes: `RunState` (merge by `state_version`),
  `ConnectionState`; `CandleSeries` and `EventLog` gain a reset for reloads.

- Screen sections (D-048): the chart, the run panel and the markers each
  have their own loading and error state and their own retry. A failing
  section shows its error in place and never blocks the others: with
  `strategy-outcomes` down, candles move and Start and Stop work, the markers
  section shows "markers temporarily unavailable" and retries with the
  reconnection backoff. The data-unavailable state of `ws-protocol.md` is the
  chart section's error state.
- Data freshness indicator (D-048), separate from the connection indicator:
  `fresh` while candle messages of the chart's stream arrive, `delayed` when
  none arrived for more than 3 x the chart stream's update interval (derived
  from `GENERATOR_CANDLE_INTERVAL_MS` and `GENERATOR_UPDATES_PER_CANDLE`,
  delivered to the page as build-time or runtime configuration), with the age
  of the last update. Computed in a `domain/` class from injected time.
- The selected timeframe is remembered in the browser's local storage and
  restored after a reload; an unreadable value falls back to M1 (D-048).
- Time on the chart axis and in tooltips is shown in the browser's local time
  zone, with the zone name visible next to the chart; all data and contracts
  stay in UTC (D-048).

Stable selectors for acceptance tests are listed in `acceptance.md`.

## Observability

- Prometheus scrapes, every 15 s, `/metrics` of the seven application
  containers that expose it (`market-data`, `strategy-execution`, `gateway` and both PHP
  containers of each PHP service; `web` has no `/metrics` and is not scraped) and RabbitMQ's built-in
  Prometheus endpoint. Static targets by container name; no service discovery
  that needs the Docker API.
- Loki receives logs from Alloy. Retention 7 days.
- Grafana: datasources and one dashboard provisioned from files. Panels:
  `up` per target; HTTP request rate and error rate per service;
  `last_closed_candle_age_seconds`; events published and stored; outbox
  pending; active runs; WebSocket connections; a logs panel filtered by
  `service` with a text search box usable for a correlation id. Anonymous
  access off; the admin password comes from its secret file.
- No alerting rules in iteration 2.

## Library substitutions

As in iteration 1: libraries named "recommended" may be replaced when they do
not work with the pinned runtime or broker; the substitution and the reason go
into the task report. Languages, frameworks named without "recommended"
(Symfony, NestJS on Express, React), components and the container list may not
be replaced.
