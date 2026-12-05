# T-I5-04 Integration, one system run, the iteration report

Complexity: design (the lead itself)
Depends on: T-I5-01, T-I5-02, T-I5-03

## Goal

All three debts are on `integration/i5`, the images built from the new Dockerfiles work together, and the results
are recorded.

## Allowed paths

`reports/**`, `plans/lead-i5.md`, `i5-build-state.md`; nothing else (a defect found here is a new brief to a
worker, not a change by the lead).

## Deliverables

1. The builds and the image comparison on the integrated code (AC-I5-13), one at a time, the log path in the report.
2. `reports/i5-summary.md` and `reports/i5-resources.md` as `acceptance.md` ("Iteration report") says, including
   the collector's data for the iteration and the CI comparison.
3. The state file and the plan updated; the records merged into `main` after the owner's acceptance; the
   documentation repository informed (D-053 and `AGENTS.md`, "Completing an iteration").

## Verification

- AC-I5-13. No `make lint`, `make test`, `make audit`, general `make compose-check` or `make contracts` on the
  integrated code (D-083 item 5, D-084 item 2); the pull requests' CI already ran them where the list required.
- The report lists every CI failure and every manual re-run of the iteration (D-069).
