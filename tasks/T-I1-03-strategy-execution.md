# T-I1-03 strategy-execution service

Complexity: standard
Depends on: T-I1-01
Can run in parallel with: T-I1-02, T-I1-04, T-I1-05

## Goal

The `strategy-execution` service of `docs/design.md`: strategy interface, the
built-in `every-fifth-candle` strategy, one run in its own OS process started
at container start, events published to Kafka.

## Allowed paths

`services/strategy-execution/**`, the `strategy-execution` entry of
`deploy/compose.yaml`, `deploy/.env.example` (strategy variables only).

## Contracts

`contracts/schemas/candle-message.schema.json`, `strategy-event.schema.json`,
`strategy-event-message.schema.json`, `contracts/streams.md`.

## Deliverables

1. Domain: `Strategy` interface, `EventDraft`, `EveryFifthCandle`, `Run`, with
   unit tests: marker on candles 5, 10, 15 and on no other; `event_time`,
   `content`, `details` as specified; the strategy is a pure object with no I/O.
2. Application: the run loop that feeds closed candles in order, assigns
   `sequence` and the UUIDv5 `event_id` per `contracts/streams.md`, and
   publishes. Unit tests with fake ports: `candle.updated` ignored, duplicate
   and out-of-order `sequence` dropped, identifiers deterministic.
3. Adapters: `KafkaLiveCandleSource`, `KafkaEventPublisher`,
   `ProcessRunLauncher`.
4. Supervisor entry point: starts one run, serves health endpoints, handles
   SIGTERM, does not restart a crashed run.
5. Dockerfile: non-root, pinned base, locked dependencies.
6. Integration test against the compose broker using a **stub candle
   producer** that publishes schema-valid closed candles at a fast pace: after
   10 candles exactly 2 events exist, both valid against the schema.

## Verification

- `make test` and `make lint` exit 0.
- The integration test passes without `market-data` running.
- Sending a malformed message to `market.candles.v1` produces one error log
  line and does not stop the run (NC-I1-03 for this service).
- Killing the run process makes `/health/ready` return 503 and the process is
  not restarted (NC-I1-05).
