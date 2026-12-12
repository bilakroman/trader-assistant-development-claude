# Trader Assistant

A personal assistant for a Forex trader: it receives market data, runs a
strategy, produces signals and shows them as markers on a price chart. It never
places orders. Iteration 2 runs on synthetic market data behind a login.

## Prerequisites

- Docker with the Compose plugin (`docker compose version` works)
- GNU Make
- git

Nothing else is installed on the host: every build, test and lint runs in
containers. The stack needs about 4 GiB of memory for containers and 2 to 3 CPU
cores. About 5 GB of free disk space are needed for the images on the first start.

## First start

```
make secrets        # creates every missing file in secrets/deploy/prod/ with a random value
make set-password   # asks for the user name and the password of the application account
make up             # builds the images, starts the 16 containers, waits up to 300 s
```

Then open <http://127.0.0.1:8080> and log in with the account you set. Choose
the timeframe (M1, M5, M15), press start to run the strategy, and stop it again.
Markers appear on every fifth closed M5 candle of a run and survive a reload.
`make down` stops everything; sessions are lost, data stays in volumes.

`make secrets` never overwrites an existing file. `make set-password` can be
repeated to change the account; restart the `gateway` container afterwards
(`docker compose -p trader-assistant -f deploy/compose.yaml restart gateway`).
The files are in `secrets/deploy/prod/` of the main working copy (every working copy
uses that one). `secrets/` holds every secret of the work and is git-ignored: never
commit it. `deploy/secrets/` holds only the `*.example` templates.

### Grafana and the administrator interfaces

Grafana is at <http://127.0.0.1:3000>, user `admin`, password in
`secrets/deploy/prod/grafana_admin_password`. The dashboard `Trader Assistant` shows
scrape targets, request and error rates, candle age, events, outbox, active runs,
WebSocket connections and logs (search box for a correlation id). `make admin-info`
prints every administrator endpoint with its user name and the path of its
password file, never a password. Everything is published on `127.0.0.1` only.

## Makefile targets

Run `make` without arguments for the list.

| Target | Does |
| --- | --- |
| `make secrets` | Creates the missing secret files with random values |
| `make set-password` | Writes `secrets/deploy/prod/app_account` (user name and Argon2id hash) |
| `make up` | Checks secrets, builds, starts all containers in waves, waits up to 300 s; on failure prints the containers that are not ready |
| `make down` | Stops and removes the containers and the network, keeps the volumes |
| `make clean` | Like `down`, and also removes the volumes (data, Kafka, Grafana) |
| `make compose-check` | Checks the rendered Compose configuration against the containers table of `docs/design.md` |
| `make admin-info` | Prints administrator endpoints and password file paths |
| `make admin-tools-up`, `make admin-tools-down` | Start and stop Kafka UI on `127.0.0.1:8081` |
| `make lint` | Formatters, linters and the boundary check of all services (stop the stack first) |
| `make test` | Unit tests of all services and tools |
| `make integration` | Integration tests against the running stack; stops `strategy-management-worker` while they run and starts it again |
| `make audit` | Vulnerability scan of every lock file; fails on findings |
| `make infra-check` | Negative access checks against the running stack |
| `make contracts` | Validates the contract set |
| `make acceptance` | Acceptance tests (restarts the stack, takes about 20 minutes) |
| `make measure` | Samples memory and CPU of the running containers and prints a table |

## Configuration

Defaults live in `deploy/.env.example` (no secrets). To change a value copy the
file to `deploy/.env` (git-ignored) and edit it; a variable set in the shell wins
over both files. Run `make up` again to apply. `COMPOSE_PROJECT_NAME` runs a
second stack under another project name.

| Variable | Service | Default | Meaning |
| --- | --- | --- | --- |
| `LOG_LEVEL` | all backend | `info` | `debug`, `info`, `warn`, `error` |
| `GENERATOR_CANDLE_INTERVAL_MS` | market-data | `2000` | Real milliseconds per M1 candle; `60000` is real time |
| `GENERATOR_UPDATES_PER_CANDLE` | market-data | `4` | Versions of a candle before it closes |
| `GENERATOR_HISTORY_CANDLES` | market-data | `4500` | M1 candles generated when the store is empty |
| `DEFAULT_STRATEGY_TIMEFRAME` | strategy-management | `M5` | Timeframe of every run |
| `SESSION_IDLE_TIMEOUT_SECONDS` | gateway | `7200` | Idle time after which the session ends |
| `WS_OUT_BUFFER` | gateway | `1000` | Outgoing WebSocket messages buffered per connection |

Secrets are never set through the environment: a variable `<NAME>_FILE` names a
file under `/run/secrets/`.

## Containers

16 long-running containers plus two one-shot initialisers (`kafka-init`,
`rabbitmq-init`) that exit 0. Start order: loki, prometheus, postgres first;
then redis, kafka, rabbitmq (and alloy); the initialisers; `market-data`,
`strategy-outcomes` and `strategy-management`; `strategy-execution`;
`gateway`; `web` and `grafana`. Each step waits for the health check of its
dependencies. Published ports, all on `127.0.0.1`: web 8080, Grafana 3000,
Prometheus 9090, RabbitMQ 15672, PostgreSQL 5432, Redis 6379, Kafka 9094,
Alloy 12201/udp (log driver). Memory limits are in `docs/design.md`.

## Logs

Backend services write one JSON object per line to stdout. They are also
collected in Loki; open Grafana, Explore, datasource Loki, and filter by `service`.

```
docker compose -p trader-assistant -f deploy/compose.yaml logs -f gateway
docker compose -p trader-assistant -f deploy/compose.yaml ps
```

## Troubleshooting

1. **`make up` stops with "missing secret".** The message names the file in
   `secrets/deploy/prod/`. Run `make secrets`; for `app_account` run `make set-password`.
2. **`make up` fails with "not ready after 300s".** The output lists the
   containers that are not ready. Read their logs (see above), most often `kafka`
   first. Every other container waits for its dependencies. Close other heavy
   programs and run `make up` again; it is safe to repeat.
3. **A port is already in use** (`bind: address already in use`). Another program
   holds one of the ports listed above. Stop it, or stop a second copy of this
   stack (`make down`), then run `make up` again.
4. **The first start is slow on two cores.** Cold image builds take several
   minutes and the infrastructure starts in waves on purpose. Run nothing else
   during the first `make up`; later starts reuse the built images and take
   about two minutes.
5. **Login does not work after a password change.** Restart the `gateway`
   container. After `make clean` run `make set-password` again if you removed
   `secrets/deploy/prod/app_account`.
6. **The page shows `reconnecting` or `data-unavailable`.** The gateway or
   market-data is restarting; wait until `docker compose ... ps` shows all
   containers healthy. The page recovers without a reload.
7. **Old data after an upgrade.** Volumes of a previous version can hold other
   Kafka accounts: run `make clean`, then start again.
