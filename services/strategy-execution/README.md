# strategy-execution

Python service: runs strategies, one OS process per run, started and stopped by commands from RabbitMQ
(`contracts/commands.md`, `docs/design.md`). Layers: `domain/`, `application/`, `adapters/`, `entrypoints/`.

- The supervisor process (`entrypoints/main.py`) consumes `strategy-execution.commands` (`CommandConsumer`), starts or
  stops run processes (`StartRun`, `StopRun`, `ProcessRunLauncher`, capacity `MAX_LIVE_RUNS`), reports `running`,
  `stopped` and `failed` on `run.status` (`AmqpStatusReporter`, publisher confirms) and announces `executor.started`.
- A run process consumes `market.candles.v1` for the run's instrument and timeframe and publishes events to
  `strategy.events.v1`. Kafka producers use no compression: the broker cannot load Snappy's native library.
- `/health/live`, `/health/ready` (command consumer connected and Kafka reachable, independent of runs) and `/metrics`
  on port 8080.
- SIGTERM: stop every run, report each `stopped` with reason `shutdown`, exit.

## Configuration

`KAFKA_BOOTSTRAP`, `KAFKA_USERNAME`, `KAFKA_PASSWORD_FILE`, `RABBITMQ_URL_HOST` (host or host:port),
`RABBITMQ_USERNAME`, `RABBITMQ_PASSWORD_FILE`, `MAX_LIVE_RUNS` (default 1), `LOG_LEVEL`.

## Toolchain convention

- `requirements.in` / `requirements.txt`: runtime dependencies and their hash lock
  (`pip-compile --generate-hashes`); `requirements-dev.in` / `requirements-dev.txt`: ruff, mypy, pytest.
- `dev/Dockerfile`: toolchain image (Python 3.12.16, locked dependencies); the Makefile builds it
  with this directory as context and mounts the directory at `/work`.
- `make lint-strategy-execution` runs `dev/lint.sh` (ruff format and lint, `mypy --strict`).
- `make test-strategy-execution` runs `dev/test.sh` (pytest, unit tests, no broker).
- `make integration-strategy-execution` runs `dev/integration.sh` (pytest marker `integration`) on the compose
  network with the secret files mounted at `/run/secrets`; needs `make up` first (market-data must run).
- Unit tests live in `tests/unit/`, integration tests in `tests/integration/`.
