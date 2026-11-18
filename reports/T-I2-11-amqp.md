# T-I2-11-amqp strategy-execution survives a RabbitMQ outage
Status: DONE
Base commit: a695606   Head commit: see PR

## What was done
Defect (NC-I2-07): a lost AMQP connection crashed the executor process; the restart sent `executor.started`, so
strategy-management ended the run `stopped/executor_restarted`.
- `adapters/resilient_amqp_session.py`: `ResilientAmqpSession` wraps connections from an `AmqpLinkSource`
  (`AmqpLinkFactory` in `amqp_session.py`). On loss it reconnects with `ReconnectBackoff` (1 s doubling to 15 s),
  re-subscribes the command queue, leaves run processes untouched. Published statuses during the outage are kept in a
  bounded buffer (1000, oldest dropped with a warning) and sent in order after the reconnect, before consuming resumes.
  Acks on a dead connection are ignored (the broker redelivers; `StartRun`/`StopRun` are idempotent).
- `ready` is false while disconnected (`CommandConsumer.is_ready` uses `is_open`), liveness unchanged.
- Logging: one warning on loss, one info on restore; failed attempts at debug.
- `executor.started` is sent once, in `main.py`, never on reconnect. The first connection still fails fast.
- New `Pause` port (`application/pause.py`) + `SystemPause`; time for the backoff is injected (`Clock`, `Pause`).
- `main.py` wires the new session.
- Tests: `tests/unit/test_resilient_amqp.py` (fake links, fake time). Integration `tests/integration/test_broker_outage.py`.
- A test container has no Docker access, so the outage is made by the host: `make outage-strategy-execution` runs the test in two phases
  (`prepare` sends run.start; host stops RabbitMQ, waits 5 s, starts it; `verify`).
  `verify` asserts: executor ready again, `running` received on a durable copy of `run.status`, no `executor.started`,
  same `process_start_time_seconds`, `/health/live` 200, `runs_active` 1.

## Verification
- `make lint-strategy-execution`: pass (ruff format, ruff check, mypy --strict).
- `make test-strategy-execution`: pass, 172 passed, 8 deselected.
- `make integration-strategy-execution` (full stack, after `make clean`): 6 passed, 2 skipped (outage phases).
- `make outage-strategy-execution`: prepare 1 passed; verify 1 passed.
- `make compose-check`: compose-check: ok.

## Deviations and substitutions
- Files outside services/strategy-execution: `Makefile` (new target `outage-strategy-execution`, `OUTAGE_FLAGS` passed to
  the strategy-execution integration run). `dev/integration.sh` runs only the outage file when `OUTAGE_PHASE` is set.
- The outage target is separate from `make integration`; it stops RabbitMQ, which also affects other consumers
  (strategy-management-worker); their reconnect behaviour was not examined.
- Not validated against the old code (the fix was not reverted to see the test fail).
- The stack needed `make clean` first because volumes held other secrets.

## Not done
nothing

## Change requests
none
