# T-I2-06 strategy-execution: command-driven runs

Complexity: standard
Depends on: T-I2-01
Can run in parallel with: T-I2-02 .. T-I2-05, T-I2-07, T-I2-08

## Goal

`strategy-execution` starts and stops run processes on commands from RabbitMQ
and reports every state, as described in `docs/design.md` and
`contracts/commands.md`.

## Allowed paths

`services/strategy-execution/**`, the `strategy-execution` entry of
`deploy/compose.yaml`, `deploy/.env.example` (its variables only).

## Contracts

`run-command.schema.json`, `run-status.schema.json`,
`candle-message.schema.json`, `strategy-event-message.schema.json`,
`commands.md` (commands, statuses, idempotency, failures), `streams.md`.

## Deliverables

1. Application use cases `StartRun`, `StopRun` and the status reporting rules
   with unit tests: idempotency of each case in `commands.md`, capacity limit,
   `process_exited`, shutdown.
2. `CommandConsumer`, `AmqpStatusReporter`; `executor.started` at start.
3. `ProcessRunLauncher` with stop, liveness and capacity; the run process of
   iteration 1 on the run's timeframe.
4. SIGTERM handling of `docs/design.md`; readiness independent of runs.
5. `/metrics` with the metrics of `docs/design.md`.
6. Integration test against the compose RabbitMQ, Kafka and `market-data`: a
   `run.start` on M5 yields `running`, then `MARKER` events on every fifth
   closed M5 candle; `run.stop` yields `stopped` and no further events; a
   repeated `run.start` with the same `command_id` yields one process only.

## Verification

- `make test` and `make lint` (ruff, mypy --strict, pytest, boundary check)
  exit 0.
- `make up` brings `strategy-execution` to healthy with no run.
- The integration test passes; every observed message validates.
- Container memory with one run after 5 minutes is below 384 MiB.
