# T-I1-07 Acceptance tests

Complexity: standard
Depends on: T-I1-06
Must be done by an agent that did not implement T-I1-02..05

## Goal

The automated checks of `docs/acceptance.md`, implemented under
`/tests/acceptance` and runnable with `make acceptance`.

## Allowed paths

`tests/acceptance/**`, the `acceptance` target of the `Makefile`, an
`acceptance` profile in `deploy/compose.yaml`.

`/tests/acceptance` is protected for every later task. This task is the only
one allowed to create it.

## Deliverables

1. One automated test per check AC-I1-01..11 and NC-I1-01..05, named by its ID.
2. A schema-validating test client used by all stream, REST and WebSocket checks.
3. `make acceptance` runs everything in containers and prints a table: ID,
   result, duration. Exit code is non-zero if any check fails.
4. Tests never modify service code or configuration other than through the
   environment variables of `docs/design.md`.

## Verification

- `make acceptance` on a healthy stack: all checks pass, three consecutive runs.
- Mutation check, performed manually and reverted: with `EveryFifthCandle`
  temporarily changed to n=4, AC-I1-04 fails; with the gateway replaying one
  old candle, the page merge test still passes and no duplicate appears.
  Describe both in the report.

## Notes

If a check fails because the implementation is wrong, do not adapt the check:
report the defect; it is fixed under T-I1-08.
