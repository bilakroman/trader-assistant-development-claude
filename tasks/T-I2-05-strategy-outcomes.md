# T-I2-05 strategy-outcomes service

Complexity: standard
Depends on: T-I2-01
Can run in parallel with: T-I2-02 .. T-I2-04, T-I2-06 .. T-I2-08

## Goal

The new `strategy-outcomes` service of `docs/design.md`: stores every strategy
event exactly once and serves the events of a run.

## Allowed paths

`services/strategy-outcomes/**`, the `strategy-outcomes` and
`strategy-outcomes-worker` entries of `deploy/compose.yaml`,
`deploy/.env.example` (its variables only).

## Contracts

`strategy-event.schema.json`, `strategy-event-message.schema.json`,
`error.schema.json`, `openapi/strategy-outcomes.openapi.yaml`, `streams.md`
(rules for `strategy.events.v1`, consumer group `strategy-outcomes`).

## Deliverables

1. Domain and application of `docs/design.md` with unit tests: idempotent
   store, paging by `after_sequence` and `limit`, `next_after_sequence`.
2. Migrations; table with the keys of `docs/design.md`; `details` preserved as
   received, unknown fields included.
3. Worker: consumer with offset commit after the write; invalid messages
   logged and skipped; database outage pauses and retries.
4. HTTP controller; health and metrics for both containers.
5. Dockerfile: one image, two commands, non-root, pinned base.
6. Integration test against the compose PostgreSQL and Kafka: 50 events
   published twice in shuffled duplicates are stored once each and served in
   order across pages; consumer stopped and restarted catches up without loss.

## Verification

- `make test` and `make lint` exit 0; `composer audit` clean.
- Both containers healthy under `make up`; memory after 5 minutes below
  160 MiB and 96 MiB.
- The integration test passes; every REST response validates.
