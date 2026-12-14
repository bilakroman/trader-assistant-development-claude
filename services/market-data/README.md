# market-data

Go service: deterministic synthetic candles, in-memory history, REST history, candle stream to
Kafka (`docs/design.md`). Layers: `domain/`, `application/`, `adapters/`, `entrypoints/`.
Implemented by task T-I1-02; this directory currently holds the toolchain and the Kafka client
smoke test (`integration/`, franz-go).

## Toolchain convention

- `go.mod` / `go.sum`: the lock. Go 1.26 (`golang:1.26.12-bookworm`), franz-go.
- `Dockerfile`, target `dev`: toolchain image (Go, golangci-lint v2.15.0, pre-downloaded modules); the Makefile
  builds it with this directory as context and mounts the directory at `/work`.
- `make lint-market-data` runs `dev/lint.sh`: `gofmt`, `go vet`, `golangci-lint` (`.golangci.yml`).
- `make test-market-data` runs `dev/test.sh`: `go test -race ./...`, no broker.
- `make integration-market-data` runs `dev/integration.sh`: `go test -race -tags integration`
  attached to the compose network with `KAFKA_BOOTSTRAP=kafka:9092`; needs `make up` first.
  Integration tests carry the build tag `integration`.
- The runtime `Dockerfile` of the service is written by T-I1-02.

`integration/kafka_smoke_test.go` creates a temporary topic, produces and consumes one message with
franz-go (`kgo`, `kadm`), then deletes the topic.

## Iteration 2 (T-I2-03)

Candles live in PostgreSQL (`adapters/postgres_candle_store.go`, embedded migrations in `adapters/migrations/`,
applied at start). M5 and M15 are aggregated from M1 (`domain/aggregator.go`). The integration test
(`make integration-market-data`) needs `make up` and reads the secret files through `/run/secrets`; it works in
a throwaway schema of the service database and under its own instrument code.

## Iteration 3 (T-I3-02)

Two sources of M1 candles behind one application loop (`MARKET_DATA_MODE`): the generator (default) and the replay of
CSV files that `market-data-import` loaded into PostgreSQL. `H1` is aggregated from M1 next to `M5` and `M15`; the
`Aggregator` tolerates gaps of the source (`docs/design-i3.md`, "Aggregation with gaps") and closes the intervals at the
end of the data (`Flush`).

- Feeds: `application.CandleFeed` with `adapters.GeneratorFeed` and `adapters.ReplayFeed`; the start-up of each
  (`HistoryLoader`, `ReplayStartup`) applies the restart policy and builds missing aggregates from stored M1 candles
  (`AggregateBackfill`).
- Endpoints: `GET /api/v1/source`, `GET /internal/v1/imported-candles` (replay mode only), `H1` in the history.
- Import: the second binary `market-data-import` (`cmd/market-data-import`) is started by the `tools` profile of
  Compose. `HISTDATA_PATH` (default `/data/histdata`), `HISTDATA_INSTRUMENTS`, `MARKET_DATA_URL`, flag `--replace`.
  One JSON log line per file and a final totals line; exit code 1 when a file failed.
- Exit code 2 of `market-data`: replay mode and nothing imported for the instrument.
- `dev/integration-stack.sh` runs the integration tests against a private PostgreSQL + Kafka project (`ta-test-<n>`)
  on throwaway secrets, without `make up`.

## Iteration 4 (T-I4-06)

`M3` (aligned to minutes divisible by 3, UTC) is aggregated from M1 by the same `Aggregator`, with the gap, closing
and end-of-data rules of the other timeframes. `ServedStreams` keeps the timeframes finest first, so the aggregates of
an M1 version are published as `M3`, `M5`, `M15`, `H1` whatever the order of `MARKET_TIMEFRAMES` (default
`M1,M3,M5,M15,H1`). The service exits at start when the variable lists a value outside the contract enum or lacks `M1`
(NC-I4-01). `AggregateBackfill` builds the M3 candles of a database of iteration 3 from its stored M1 candles; the
timeframe column is plain `text`, so no migration is needed.

## Iteration 9 (T-I9-03)

The replay can be paused (`POST /api/v1/source/pause`, `/resume`; `streams.md`, candles rule 10). `application.ReplayControl`
owns the pause: the ingestion does every store and publish through a `FeedRun`, a pause ends the run and answers once the
work in hand is done, and a resume opens a new run that reads the feed again from the candle after the last published one,
so the pace counts from the resume. The pause is kept in memory only. The import refuses a paused replay as a running one.
