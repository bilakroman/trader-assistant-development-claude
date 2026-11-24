# T-I3-01 Separate test stacks, ports and configuration variables

Complexity: simple
Depends on: -
Can run in parallel with: T-I3-02, T-I3-03, T-I3-05

## Goal

Test runs get their own Compose project, volumes, secrets and ports and cannot
touch the working stack; the stack-wide configuration variables of iteration 3
exist in Compose. Closes the iteration 2 defect (`kafka-init` fails after an
acceptance run).

## Allowed paths

`deploy/compose.yaml`, `deploy/.env.example`, `deploy/.env.replay.example`,
`Makefile`, `tools/**` (runner and secrets helpers), `tests/run-*` scripts that
start stacks (not `tests/acceptance/**`).

## Contracts

None. Read `docs/design-i3.md`: "Test stacks are separate from the working
stack", "Configuration", "Makefile targets".

## Deliverables

1. Host ports as variables with the working defaults and the 10000 offset for
   test runs; `GELF_PORT` read by the logging driver address.
2. A single place (script or Makefile include) that sets the project name for
   test runs to `ta-test` and refuses a run whose project name equals the
   working one or whose secrets directory is `deploy/secrets`; used by every
   target that starts a stack for tests (`integration`, `outage-*`,
   `acceptance`, `acceptance-regression`, `measure`).
3. `make clean-test`; `make clean` limited to its own project.
4. Variables `MARKET_DATA_MODE`, `MARKET_INSTRUMENT`, `MARKET_TIMEFRAMES`,
   `REPLAY_*`, `UPDATE_INTERVAL_MS`, `FRESHNESS_FLOOR_MS`, `MARKET_DATA_URL`
   (strategy-execution) wired in Compose with the defaults of `design-i3.md`;
   `MARKET_INSTRUMENT` replaces `GENERATOR_INSTRUMENT` and `SERVED_INSTRUMENTS`;
   memory limits of `design-i3.md`, "Resources".
5. The `tools` profile with the `market-data-import` service entry (the image
   comes from T-I3-02); `.env.replay.example`.
6. `make compose-check` extended by rule 6 of the design and the new limits.

## Verification

- `make compose-check` and `make lint` exit 0.
- Create a throwaway project with its own volumes, run `make up` for the
  working project and `make acceptance`-style startup for `ta-test`; both
  reach ready, neither changes the other's volumes.
- `make clean-test` removes only `ta-test*`.
