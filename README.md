# Trader Assistant

A personal assistant for a Forex trader: it receives market data, runs
strategies, produces signals and shows them on a price chart. It never places
orders. Iteration 1 runs on synthetic market data.

## Prerequisites

- Docker with the Compose plugin (`docker compose version` works)
- GNU Make
- git

Nothing else is installed on the host: every build, test and lint runs in
containers. About 4 GiB of memory for containers and 2 CPU cores are enough.

## Quick start

```
make up
```

Builds the images, starts the containers in dependency order and waits up to
180 s until all are ready. Then open <http://127.0.0.1:8080>: the chart shows
300 candles of history, a new candle every 2 s and a marker on every fifth
candle. `make down` stops everything.

## Makefile targets

Run `make` without arguments for the list.

| Target | Does |
| --- | --- |
| `make up` | Builds images, starts all containers, waits up to 180 s for readiness; on failure prints the containers that are not ready |
| `make down` | Stops and removes the containers and the network |
| `make clean` | Like `down`, and also removes the Kafka volume of this project (images are kept) |
| `make lint` | Formatters and linters of all services and tools, plus `tools/check-boundaries` |
| `make test` | Unit tests of all services and tools, each in its own container |
| `make contracts` | Validates the contract set (`contracts/validate.py`) |
| `make integration` | Integration tests of the services against the running broker (run `make up` first) |
| `make acceptance` | Acceptance tests against a running stack (added by a later task) |
| `make measure` | Samples memory and CPU of the running containers and prints a table |

## Configuration

Defaults live in `deploy/.env.example` (no secrets). To change a value copy the
file to `deploy/.env` (git-ignored) and edit it; a variable set in the shell wins
over both files. Run `make up` again to apply. `COMPOSE_PROJECT_NAME` runs a
second stack under another project name.

| Variable | Service | Default | Meaning |
| --- | --- | --- | --- |
| `KAFKA_BOOTSTRAP` | all backend | `kafka:9092` | Broker address |
| `LOG_LEVEL` | all backend | `info` | `debug`, `info`, `warn`, `error` |
| `GENERATOR_INSTRUMENT` | market-data | `EURUSD` | Instrument code |
| `GENERATOR_SEED` | market-data | `42` | Seed of the deterministic generator |
| `GENERATOR_START_TIME` | market-data | `2026-01-05T00:00:00Z` | Synthetic time of candle 0 |
| `GENERATOR_CANDLE_INTERVAL_MS` | market-data | `2000` | Real milliseconds per M1 candle; `60000` is real time |
| `GENERATOR_UPDATES_PER_CANDLE` | market-data | `4` | Versions of a candle before it closes |
| `GENERATOR_HISTORY_CANDLES` | market-data | `300` | Closed candles available at startup |
| `HISTORY_CAPACITY` | market-data | `5000` | Maximum candles kept in memory; oldest dropped |
| `STRATEGY_ID` | strategy-execution | `every-fifth-candle` | Strategy started at container start |
| `STRATEGY_INSTRUMENT`, `STRATEGY_TIMEFRAME` | strategy-execution | `EURUSD`, `M1` | Stream the run consumes |
| `MARKET_DATA_URL` | gateway | `http://market-data:8080` | Internal API |
| `WS_OUT_BUFFER` | gateway | `1000` | Outgoing messages buffered per connection |

## Containers

Start order: `kafka` -> `kafka-init` -> `market-data` -> `strategy-execution`
and `gateway` -> `web`; each waits for the health check of its dependency. Only
`web` is published, on `127.0.0.1:8080`; it serves the page and proxies `/api/`
and `/ws` to the gateway. Memory limits: kafka 640 MiB, kafka-init 256 MiB,
market-data 96 MiB, strategy-execution 768 MiB, gateway 256 MiB, web 48 MiB.

## Logs

Backend services write one JSON object per line to stdout with `timestamp`,
`level`, `service`, `message` and, when available, `correlation_id`.

```
docker compose -p trader-assistant -f deploy/compose.yaml logs -f gateway
docker compose -p trader-assistant -f deploy/compose.yaml logs --since 5m
docker compose -p trader-assistant -f deploy/compose.yaml ps
```

Set `LOG_LEVEL=debug` in `deploy/.env` for more detail (health probes of
market-data are logged at debug only).

## Troubleshooting

1. **`make up` fails with "not ready after 180s".** The output lists the
   containers that are not ready. Read their logs (see above), most often
   `kafka` first; a slow or memory-starved machine delays the broker, and every
   other container waits for it. Close other heavy programs and run `make up`
   again; it is safe to repeat.
2. **Port 8080 is already in use** (`bind: address already in use`). Another
   program holds `127.0.0.1:8080`. Stop it, or stop a second copy of this stack
   (`make down`), then run `make up` again.
3. **The page opens but shows `disconnected` or no candles.** The gateway or
   market-data is not ready or was restarted: check `docker compose ... ps` for
   `unhealthy` or restarting containers and read the logs of `gateway` and
   `market-data`, then reload the page. After a `make clean` or a broker
   volume reset, restart the whole stack with `make down && make up`, because
   the services start reading from new messages only.
