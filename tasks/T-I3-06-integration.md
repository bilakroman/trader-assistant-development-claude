# T-I3-06 Integration of the full stack

Complexity: standard
Depends on: T-I3-01 .. T-I3-05

## Goal

All services work together in generator mode and in replay mode on the fixture
files; the stack comes up from clean state in both modes.

## Allowed paths

`deploy/**`, `Makefile`, `tools/**`, `tests/integration/**`,
`services/*/` for defects found (report each).

## Deliverables

1. Fixture files for integration only, in `tests/integration/fixtures/` (the
   protected acceptance fixtures come in T-I3-07).
2. `make up` in replay mode with the fixture; the page shows the replay; a run
   of each demo strategy works end to end.
3. Generator mode unchanged: the iteration 2 flow works with the new defaults
   (18000 history candles, H1).
4. Upgrade check: a database of iteration 2 (volume of an iteration 2 stack
   copied to a test project) is migrated at start and gets its H1 candles.

## Verification

- `make up`, `make test`, `make integration`, `make compose-check`,
  `make lint` exit 0; both modes reach ready in 300 s.
- A short written list of defects found and the task that owned each.
