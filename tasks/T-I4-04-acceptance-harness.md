# T-I4-04 Acceptance harness: sets, stubs, selection, runners

Complexity: design
Depends on: T-I4-02, T-I4-03

## Goal

The structure of the split acceptance suite (owner decision D-067), proven on
one service set. Given to an agent that did not write the services.

## Allowed paths

`tests/acceptance/**`, `Makefile` (acceptance targets only), `deploy/compose.yaml`
(the `acceptance` service and test-only profiles only; nothing of the
permanent stack), `.gitignore` (`tests/acceptance/.runs/`).

## Contracts

All of `/contracts` (the stubs answer from them). `docs/design-i4.md`
("Acceptance suite: sets"), `docs/acceptance-i4.md`.

## Deliverables

1. Directory structure of `design-i4.md`; the shared library and the oracle
   of iteration 3 kept and reused.
2. Contract stubs (one program, roles `market-data`, `strategy-management`,
   `strategy-outcomes`, `gateway` with REST and `/ws`): request and answer
   validation against `/contracts`, scenario data from fixtures, request
   recording, network aliases of the replaced services.
3. `run-set.sh`: start of a set from the table, check of the started
   containers (AC-I4-03), checks, summary file, removal of its own project on
   exit, failure and interrupt (AC-I4-05), `ACCEPTANCE_KEEP_STACK`,
   `ACCEPTANCE_FORCE_FAIL`, duration.
4. `selection.yaml`, `select.py`, the selftest with the example table
   (AC-I4-04), `CATALOG.md` with its self-check (AC-I4-06; at this step the
   catalog may mark ids as "not moved yet", the self-check accepts that marker
   only until T-I4-05 removes it).
5. Make targets of `design-i4.md` ("Makefile targets"); `make acceptance`
   keeps working for the iteration 3 suite until T-I4-05 replaces it, under the
   name `make acceptance-i3` for that period.
6. The `strategy-outcomes` set complete: its checks moved, NC-I4-03 and NC-I4-04
   for that set.
7. Every set directory exists with its Compose overlay and an empty check
   list, so T-I4-05 only adds checks.

## Verification

- `make acceptance-selftest` exits 0.
- `make acceptance-set SET=strategy-outcomes` passes, starts only the
  containers of its row, leaves nothing behind (also with
  `ACCEPTANCE_FORCE_FAIL=1` and after SIGINT).
- `make acceptance-plan BASE=origin/integration/i4` on this branch selects
  every set (shared test code changed) and says why.
