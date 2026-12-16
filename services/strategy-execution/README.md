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
- Contract set 1.5.0: `details.marker_position`, `marker_group`, `marker_symbol`, `marker_text` and `marker_color`
  are optional, validated as the schema says and sent only when set (an empty string is set); no strategy sets them.
- `/metrics` besides the runtime defaults: `runs_active`, `run_commands_total` (`type`, `result`),
  `strategy_events_published_total`, `run_candles_processed_total` (`timeframe_role`), `http_requests_total` and
  `http_request_duration_seconds` (`method`, `route`, `status`), and per `timeframe`, over all runs,
  `market_structure_missed_versions_total` (no real version by its deadline, or skipped by a later one),
  `market_structure_late_versions_total` (a real version of a missed one arrived, taken or not) and
  `market_structure_recoveries_total` (a missed version rebuilt from a lower timeframe). The warm-up is not
  counted. Each case is also one info log line `version incident` (`run_id`, `timeframe`, `minute`, `kind`).
- Strategies (`domain/`): `every-fifth-candle`, `demo-buy`, `demo-sell`, `demo-message`, `demo-h1-direction`, all on
  `M5`, and `market-structure` (`domain/market_structure/`, main timeframe `M1`, below); a new one is a class plus one
  line in `entrypoints/strategy_catalog_factory.py`.
- `/health/live`, `/health/ready` (command consumer connected and Kafka reachable, independent of runs) and `/metrics`
  on port 8080.
- SIGTERM: stop every run, report each `stopped` with reason `shutdown`, exit.

## Configuration

`KAFKA_BOOTSTRAP`, `KAFKA_USERNAME`, `KAFKA_PASSWORD_FILE`, `RABBITMQ_URL_HOST` (host or host:port),
`RABBITMQ_USERNAME`, `RABBITMQ_PASSWORD_FILE`, `MAX_LIVE_RUNS` (default 1), `MARKET_DATA_URL` (default
`http://market-data:8080`), `LOG_LEVEL`.

Settings of `market-structure` (`docs/market-structure.md`; defaults are the starting values of the rules):

| Variable | Default | Rule |
| --- | --- | --- |
| `MARKET_STRUCTURE_ATR_PERIOD_H1`, `_M5`, `_M3` | `7` | MS-21: ATR period per timeframe (default: owner's decision, CR-T-I9-09-1) |
| `MARKET_STRUCTURE_ATR_MULTIPLIER_H1`, `_M5`, `_M3` | `2` | MS-21: multiplier per timeframe (default: owner's decision, CR-T-I9-09-1) |
| `MARKET_STRUCTURE_DEADLINE_FRACTION` | `2/3` | MS-33: the deadline of a version is this part of the interval between M1 versions after its M1 version was published |
| `MARKET_STRUCTURE_LATE_VERSIONS` | `on` | MS-35: `off` skips every late version; the recovery of gaps still works |

`deploy/compose.yaml` does not pass these variables yet, so the stack runs with the defaults; to try other values,
add them to the `environment` of `strategy-execution` in a local Compose override.

## The strategy `market-structure`

The market structure module (`docs/market-structure.md`) marks H1, M5 and M3; M1 is its clock and the source of
recovery. It receives every version of M1, M3, M5 and H1 (`CandleDelivery.EVERY_VERSION`) and emits `MARKER` events
with `details.marker_id`, `details.marker_action` and `details.timeframe` (H1, M5 or M3); `event_time` is the M1
minute the event relates to.

- Warm-up (MS-24, MS-26): H1 and M1 of the 30 days before the start, then M5 and M3 from the earliest level of the
  last two closed H1 pairs (the whole month when there are fewer). Every history candle is taken as versions rebuilt
  from its M1 candles minute by minute, so a level stands on the M1 minute of its extremum. At the end the kept state
  is published as `create` events; nothing of the warm-up itself is emitted. In replay mode the history comes from
  `/internal/v1/imported-candles`.
- Live (MS-29 .. MS-36): every M1 version makes one version of M3, M5 and H1 due; a version missing at its deadline
  is rebuilt from M1; a jump of the M1 sequence is a loss in the stream and the lost range is read from the history;
  late versions follow the table of MS-35; events are released only when every timeframe reflects their minute.
- Every history request is logged as one JSON line `"message":"history request"` with `requested_at`, `range_from`,
  `range_to`, `instrument`, `timeframe`, `reason` (`warm-up`, `candle did not arrive`, `version did not arrive`),
  `warm_up`, `result` (`complete`, `partial`, `no data`) and `candles` (MS-34).

How to run it in the dev stack: set in `deploy/.env` (or the environment of `make dev-up`)

```
DEFAULT_STRATEGY_ID=market-structure
DEFAULT_STRATEGY_TIMEFRAME=M1
KNOWN_STRATEGY_IDS=every-fifth-candle,demo-buy,demo-sell,demo-message,demo-h1-direction,market-structure
MARKET_DATA_MODE=replay
```

import the history (`make import-histdata`), start the stack and a run from the page; `market-data` must serve M1,
M3, M5 and H1 (`MARKET_TIMEFRAMES`). The generator mode works too, with its shorter history.

Memory (design-i7 item 7): `python -m tests.memory.measure_market_structure [days]` in the dev image prints the peak
of `tracemalloc` for a warm-up month and `days` of live versions.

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
