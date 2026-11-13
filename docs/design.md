# Design, iteration 1

Goes to `/docs/design.md` of the development repository. Protected.

## Repository layout

```
/AGENTS.md                  rules for agents (protected)
/CLAUDE.md                  one line: "@AGENTS.md" (protected)
/Makefile                   single entry point for every routine command
/contracts/                 contract set (protected)
/docs/                      design.md, acceptance.md (protected)
/deploy/
  compose.yaml              all containers, limits, health checks, start order
  .env.example              safe default configuration
  kafka/create-topics.sh    explicit topic creation
/services/
  market-data/              Go
  strategy-execution/       Python
  gateway/                  TypeScript, Node.js, NestJS on Express
  web/                      TypeScript, React, Vite; nginx at runtime
/tests/
  acceptance/               end-to-end and contract conformance tests (protected)
/tools/                     architecture boundary check, resource measurement
/reports/                   completion reports, one per task
/change-requests/           open change requests
/.github/workflows/ci.yaml
```

Each service is self-contained: its own dependency manifest, lock file,
Dockerfile, tests and README. A service directory can be moved to its own
repository without code changes.

## Service structure

Every backend service uses the same four layers. Dependencies point inward only.

```
domain/        entities, value objects, domain services. No I/O, no framework.
application/   use cases and ports (interfaces the use cases need).
adapters/      implementations of ports: Kafka, HTTP client, memory store, clock.
entrypoints/   HTTP handlers, consumers, process main. Wiring and translation only.
```

`tools/check-boundaries` fails the build when a file under `domain/` imports
anything outside the language's standard library and the service's own `domain/`
package, or when `application/` imports `adapters/` or `entrypoints/`.

## Makefile targets

| Target | Does |
| --- | --- |
| `make up` | Builds images and starts all containers in dependency order; returns when all are ready or fails after 180 s |
| `make down` | Stops and removes containers; `make clean` also removes volumes |
| `make test` | Unit tests of all services, each in its own container |
| `make lint` | Formatters and linters of all services, plus `tools/check-boundaries` |
| `make contracts` | Runs `contracts/validate.py` |
| `make acceptance` | Runs `/tests/acceptance` against a running stack |
| `make measure` | Samples memory and CPU of all containers and prints a table |

No language toolchain is required on the host: every target runs in containers.

## Containers

| Container | Image base | Memory limit | CPU limit | Published port | Ready when |
| --- | --- | --- | --- | --- | --- |
| `kafka` | `apache/kafka`, pinned | 640 MiB, heap 256 MiB | 1.0 | none | broker answers metadata request |
| `kafka-init` | same | 256 MiB | 0.5 | none | one-shot: topics exist, then exits 0 |
| `market-data` | distroless or alpine | 96 MiB | 0.5 | none | history generated, producer connected |
| `strategy-execution` | `python`, slim, pinned | 768 MiB | 1.0 | none | run process consuming |
| `gateway` | `node`, slim, pinned | 256 MiB | 0.5 | none | consumers connected, market-data reachable |
| `web` | `nginx`, alpine, pinned | 48 MiB | 0.25 | `127.0.0.1:8080` | nginx answers |

Start order: `kafka` -> `kafka-init` -> `market-data` -> `strategy-execution`
and `gateway` -> `web`, each waiting for the health check of its dependency.

`web` is the only published container. Its nginx serves the built application
and proxies `/api/` and `/ws` to `gateway:8080`.

## Configuration

Environment variables, defaults in `deploy/.env.example`.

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

## market-data (Go)

Recommended: standard library `net/http`; Kafka client `franz-go`.

Domain:
- `Candle` value object, validated on construction (high >= max(open, close),
  low <= min(open, close)).
- `Generator`: a stateless class whose output depends only on
  `(seed, candle index, step)` and yields a candle version. A bounded random walk around 1.08000 with 5 decimal places. Must
  use an explicitly seeded, version-stable algorithm implemented in the domain
  (for example SplitMix64 or a hash of the inputs), never the standard library's
  global random source. The `open` of candle N+1 equals the `close` of candle N.
- `Timeline`: maps a candle index to synthetic `open_time`
  (`GENERATOR_START_TIME` + index minutes).

Ports (in `application/`): `MarketDataProvider` (stream of candle versions),
`CandleStore` (append version, query range), `CandlePublisher`, `Clock`.

Adapters: `SyntheticProvider` (drives `Generator` by `Clock` ticks),
`MemoryCandleStore` (bounded ring buffer), `KafkaCandlePublisher`.

Behaviour:
1. At startup the provider emits `GENERATOR_HISTORY_CANDLES` closed candles
   immediately (indices 0..H-1) into the store **without** publishing them to
   Kafka, then continues from index H at the configured pace.
2. Each live candle gets `GENERATOR_UPDATES_PER_CANDLE` versions spread evenly
   over the interval; the last one is the closed version.
3. Every live version is stored and then published. `sequence` starts at 1 for
   the first stored version and increases by 1 per version.
4. `GET /api/v1/candles` reads from the store only.

`MarketDataProvider` is the boundary where a real provider is attached later;
nothing outside `SyntheticProvider` may know that data is generated, except the
`source` field it sets.

## strategy-execution (Python)

Recommended: Python 3.12+, `confluent-kafka`, standard library
`multiprocessing` for run processes. No web framework; health endpoints via a
minimal standard-library HTTP server.

Domain:
- `Strategy` interface:
  `on_candle(candle: Candle) -> list[EventDraft]`, called once per **closed**
  candle in order. A strategy has no access to I/O, time or randomness other
  than through its arguments.
- `EventDraft`: type, event_time, content, details. The framework, not the
  strategy, assigns `run_id`, `sequence` and `event_id`.
- `EveryFifthCandle(n=5)`: counts closed candles since the run started; on
  every n-th returns one `MARKER` draft with `event_time` = that candle's
  `open_time`, `content.text` = the count of the candle within the run,
  `details` = instrument, timeframe, price = candle close.
- `Run`: run_id, strategy_id, instrument, timeframe, parameters, state.

Ports: `CandleSource` (ordered closed candles for a run), `EventPublisher`,
`RunLauncher` (start a run, report its state).

Adapters: `KafkaLiveCandleSource` (drops `candle.updated`, deduplicates by
`sequence`), `KafkaEventPublisher`, `ProcessRunLauncher` (one OS process per
run).

Behaviour:
1. The supervisor process starts, creates one `Run` with a fresh UUIDv4
   `run_id` from `STRATEGY_*` settings and launches it through `RunLauncher`.
2. The run process consumes from the latest offset, feeds closed candles to the
   strategy, assigns identifiers and publishes events.
3. If the run process exits unexpectedly the supervisor logs it at error level,
   reports not-ready and does **not** restart it.
4. On SIGTERM the supervisor stops the run process gracefully.

`RunLauncher` is the boundary replaced later by command-driven launch
(iteration 2) and by a Kubernetes job (post-MVP). `CandleSource` is the boundary
where a historical source is added in MVP.

## gateway (TypeScript, Node.js, NestJS on Express)

Fixed: Node.js, NestJS with the Express adapter (owner decision D-032 of the
documentation repository). Recommended: `@nestjs/platform-ws`, Kafka client
`@confluentinc/kafka-javascript`.

NestJS decorators and modules live in `entrypoints/` and in the wiring of
`adapters/`. Classes under `domain/` and `application/` are plain TypeScript
without NestJS imports; they are registered in modules from the outside.

Modules: `candles` (REST proxy use case), `realtime` (subscriptions and
fan-out), `access` (guard), `health`.

Ports: `CandleHistoryClient` (HTTP to market-data), `CandleFeed` and
`StrategyEventFeed` (Kafka consumers), `AccessPolicy`.

Behaviour:
1. `GET /api/v1/candles` validates the query, forwards it to market-data with
   the correlation id, returns the body unchanged. Upstream failure maps to 502
   `UPSTREAM_UNAVAILABLE`, `retryable: true`.
2. `/ws` implements `ws-protocol.md`. The subscription registry is in memory.
3. `AccessPolicy` has one implementation, `AllowAll`. Both the REST guard and
   the WebSocket handshake call it. Iteration 2 adds a session-based
   implementation without touching controllers.
4. The gateway holds no domain data and keeps no history of candles or events.

## web (TypeScript, React)

Recommended: React, Vite, TradingView Lightweight Charts, Vitest.

Structure: `domain/` (candle and event model classes; merge rules as methods
of `CandleSeries` and `EventLog` classes without side effects outside the object),
`api/` (REST and WebSocket clients), `ui/` (components).

Behaviour:
1. Implements the loading order and merge rules of `ws-protocol.md`.
2. Shows one chart, a visible "synthetic data" label when candle `source` is
   `synthetic`, and a connection indicator with two states: connected,
   disconnected.
3. Draws a marker for each `MARKER` event received while the page is open.
   Events of other types are kept in memory and not drawn.
4. Chart time axis shows the synthetic time of the data in UTC.
5. Elements used by acceptance tests carry stable `data-testid` attributes
   listed in `acceptance.md`.

## Library substitutions

Libraries named "recommended" may be replaced when they do not work with the
pinned broker or runtime version. The first task verifies each Kafka client
against the pinned broker. A substitution is recorded in the task report with
the reason. Languages, frameworks named in this file without "recommended",
and components may not be replaced.
