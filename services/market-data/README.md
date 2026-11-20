# market-data

Go service: deterministic synthetic candles, in-memory history, REST history, candle stream to
Kafka (`docs/design.md`). Layers: `domain/`, `application/`, `adapters/`, `entrypoints/`.
Implemented by task T-I1-02; this directory currently holds the toolchain and the Kafka client
smoke test (`integration/`, franz-go).

## Toolchain convention

- `go.mod` / `go.sum`: the lock. Go 1.26 (`golang:1.26.11-bookworm`), franz-go.
- `dev/Dockerfile`: toolchain image (Go, golangci-lint v2.15.0, pre-downloaded modules); the Makefile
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
