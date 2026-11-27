# T-I4-05 Moving the earlier checks into the sets

Complexity: standard
Depends on: T-I4-04

## Goal

Every check of iterations 1 .. 3 runs in its set with its pass condition
unchanged; the old runners are gone. Given to an agent that did not write the
services. Long task: one step per set, a fresh worker per "run and fix" cycle
(D-053 rule 6).

## Allowed paths

`tests/acceptance/**`, `Makefile` (acceptance targets only).

## Contracts

All of `/contracts`. `docs/design-i4.md` ("Where the existing checks go",
"Rules of the move"), `docs/acceptance.md`, `docs/acceptance-i3.md`,
`docs/acceptance-i4.md` (AC-I4-02, AC-I4-03, AC-I4-05, AC-I4-07).

## Deliverables

1. Steps, in this order: `market-data`, `strategy-execution`,
   `strategy-management`, `gateway`, `web`, `system`. Each step moves the
   checks of its set, runs the set, records the duration in the plan.
2. `CATALOG.md` complete: no "not moved yet" markers; split and merged checks
   described.
3. AC-I4-02 in the system set; AC-I4-03 and AC-I4-05 for every set.
4. Old runners and the `checks/` directory removed; `make acceptance` is the
   selection target; `make acceptance-i3` and `make acceptance-regression`
   removed.
5. A short table in the report: per set the number of checks, the duration,
   and every check that was split, merged or re-implemented against stubs,
   with the reason.

## Verification

- `make acceptance-selftest` exits 0.
- `make acceptance-all` from a clean state passes against the services of
  iteration 3 (no service code changed besides T-I4-01 .. 03); the
  durations are printed.
- No pass condition of an earlier check is weaker than before: the lead
  compares the catalog with the acceptance documents before accepting
  (gate "Split accepted").
