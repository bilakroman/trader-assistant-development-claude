# strategy-execution

Python service: runs strategies, one OS process per run, started and stopped by commands from RabbitMQ
(`contracts/commands.md`, `docs/design.md`). Layers: `domain/`, `application/`, `adapters/`, `entrypoints/`.

- The supervisor process (`entrypoints/main.py`) consumes `strategy-execution.commands` (`CommandConsumer`), starts or
  stops run processes (`StartRun`, `StopRun`, `ProcessRunLauncher`, capacity `MAX_LIVE_RUNS`), reports `running`,
  `stopped` and `failed` on `run.status` (`AmqpStatusReporter`, publisher confirms) and announces `executor.started`.
- A run process starts in this order: subscribe to `market.candles.v1` for the run's instrument and the strategy's
  main and extra timeframes and buffer, warm up the windows through `CandleHistory` (`MarketDataHistoryClient`,
  `GET /api/v1/candles` of `market-data`), apply the buffered candles, then process closed candles and publish
  events to `strategy.events.v1`. The strategy is not called for warm-up candles. A `404` for a declared timeframe
  ends the process with exit code 3 (reported `start_rejected`); a candle earlier than the previous one of its key
  ends it with exit code 4 (reported `data_rewound`). Kafka producers use no compression: the broker cannot load
  Snappy's native library.
- Contract set 1.4.0: a strategy declares its `CandleDelivery`: `CLOSED` (closed candles of the main timeframe, the
  extra timeframes as context; all demo strategies) or `EVERY_VERSION` (every `candle.updated` and `candle.closed` of
  its timeframes in the order of the topic). A strategy may declare a time-range warm-up (`TimeRangeWarmUp`): the run
  takes the start moment (`MarketDataAnalysisStart`: in replay mode the end of the minute of `cursor_time` of
  `GET /api/v1/source`, otherwise the clock), serves the strategy's `HistoryRequest`s through one port
  (`CandleRangeHistory`: `GET /internal/v1/imported-candles` paged by 5000 in replay mode, `GET /api/v1/candles`
  with from/to paged by 1000 otherwise; only candles complete by the start moment), and publishes the drafts of
  `finish()` before the first live candle. Events carry `details.marker_id` and `details.marker_action` when the
  strategy sets them.
- Strategies (`domain/`): `every-fifth-candle`, `demo-buy`, `demo-sell`, `demo-message`, `demo-h1-direction`, all on
  `M5`; a new one is a class plus one line in `entrypoints/strategy_catalog_factory.py`.
- `/health/live`, `/health/ready` (command consumer connected and Kafka reachable, independent of runs) and `/metrics`
  on port 8080.
- SIGTERM: stop every run, report each `stopped` with reason `shutdown`, exit.

## Configuration

`KAFKA_BOOTSTRAP`, `KAFKA_USERNAME`, `KAFKA_PASSWORD_FILE`, `RABBITMQ_URL_HOST` (host or host:port),
`RABBITMQ_USERNAME`, `RABBITMQ_PASSWORD_FILE`, `MAX_LIVE_RUNS` (default 1), `MARKET_DATA_URL` (default
`http://market-data:8080`), `LOG_LEVEL`.

## Toolchain convention

- `requirements.in` / `requirements.txt`: runtime dependencies and their hash lock
  (`pip-compile --generate-hashes`); `requirements-dev.in` / `requirements-dev.txt`: ruff, mypy, pytest.
- `Dockerfile`, target `dev`: toolchain image (Python 3.12.16, locked dependencies); the Makefile builds it
  with this directory as context and mounts the directory at `/work`.
- `make lint-strategy-execution` runs `dev/lint.sh` (ruff format and lint, `mypy --strict`).
- `make test-strategy-execution` runs `dev/test.sh` (pytest, unit tests, no broker).
- `make integration-strategy-execution` runs `dev/integration.sh` (pytest marker `integration`) on the compose
  network with the secret files mounted at `/run/secrets`; needs `make up` first (market-data must run).
  `tests/integration/test_demo_strategies.py` needs only Kafka and its secrets: it runs real run processes against a
  stub `market-data` (REST on a loopback port and a scripted stream published as the `market-data` account).
- Unit tests live in `tests/unit/`, integration tests in `tests/integration/`.
