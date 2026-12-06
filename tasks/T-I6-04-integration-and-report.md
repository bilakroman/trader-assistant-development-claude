# T-I6-04 Integration, the checks of the iteration, the iteration report

Complexity: design (the lead itself)
Depends on: T-I6-01, T-I6-02, T-I6-03

## Goal

Both debts are on `integration/i6`, the production images are unchanged, the real runs of the acceptance are done
and recorded.

## Constraints that matter

- A defect found here is a new brief to a worker, not a change by the lead.
- No `make lint`, `make test`, `make audit`, general `make compose-check` or `make contracts` on the integrated
  code (D-083 item 5, D-084 item 2); the pull requests' CI ran them where the list required.
- No system set, no `make acceptance-all`, no prod acceptance, no full dev acceptance, no run of a set other than
  those that `acceptance.md` names (D-080).
- Once, by hand, before the acceptance, the cache of every image is warmed by one full run (D-089 item 2).

## Deliverables

1. AC-I6-16 on the integrated code; the real runs of AC-I6-01 .. 06 and AC-I6-15 that are not yet done on the
   integrated code, one at a time, with the log paths in the report.
2. `reports/i6-summary.md`, `reports/i6-resources.md`, `reports/i6-findings.md`, `reports/i6-pushes.md` as
   `acceptance.md` ("Iteration report") says, including the collector's data and the time blocks.
3. The state file and the plan updated; the records merged into `main` after the owner's acceptance; the
   documentation repository informed (D-053 and `AGENTS.md`, "Completing an iteration").

## Verification

- AC-I6-16 and the real runs as written in `acceptance.md`.
- The report lists every CI failure and every manual re-run of the iteration (D-069), and the findings file has the
  column of consequences.
