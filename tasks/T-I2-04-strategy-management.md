# T-I2-04 strategy-management service

Complexity: standard
Depends on: T-I2-01
Can run in parallel with: T-I2-02, T-I2-03, T-I2-05 .. T-I2-08

## Goal

The new `strategy-management` service of `docs/design.md`: runs and their
life cycle, REST API, outbox, commands to the executor, statuses from it,
run state stream.

## Allowed paths

`services/strategy-management/**`, the `strategy-management` and
`strategy-management-worker` entries of `deploy/compose.yaml`,
`deploy/.env.example` (its variables only).

## Contracts

`run.schema.json`, `run-message.schema.json`, `run-command.schema.json`,
`run-status.schema.json`, `error.schema.json`,
`openapi/strategy-management.openapi.yaml`, `commands.md` (all of it),
`streams.md` (rules for `strategy.runs.v1`).

## Deliverables

1. Domain: `Run` aggregate and `RunState` with unit tests for every row of the
   transition table in `commands.md`, every illegal transition, and
   `state_version` increments.
2. Application use cases of `docs/design.md` with unit tests using in-memory
   ports, including: second start while active -> conflict; stop of a
   terminal run is a no-op; `executor.started` stops every active run;
   start timeout; a late `running` for a terminal run sends `run.stop`.
3. Doctrine mappings outside the domain, migrations, the partial unique index
   for one active run.
4. Outbox: state change and outgoing messages in one transaction; the worker
   relays in commit order with publisher confirms (RabbitMQ) and `acks=all`
   (Kafka); a message is marked sent only after confirmation.
5. HTTP controllers of the OpenAPI document; worker command with status
   consumer, outbox relay and timeout loop; health and metrics for both
   containers.
6. Dockerfile: one image, two commands, non-root, pinned base, production
   Composer install with the lock file.
7. Integration tests against the compose PostgreSQL, RabbitMQ and Kafka:
   start -> command on `strategy-execution.commands` -> simulated `running`
   status -> `running` on `strategy.runs.v1`; outbox survives a RabbitMQ
   outage of 10 s (command delivered afterwards); malformed status is
   dead-lettered.

## Verification

- `make test` and `make lint` (PHP-CS-Fixer, PHPStan, PHPUnit, boundary
  check) exit 0; `composer audit` clean.
- Both containers healthy under `make up`; memory after 5 minutes below
  160 MiB and 96 MiB.
- `curl` from inside the network: `POST /api/v1/runs` with
  `{"instrument": "EURUSD"}` -> 202 `starting`, `timeframe` `M5`;
  again -> 409; `GET /api/v1/runs/latest` returns it; with no executor it
  becomes `failed` / `start_timeout` after 60 s.
- Every message the integration tests observe validates against its schema.
