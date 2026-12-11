# T-I7-06 Integration, the checks of the iteration, the live check, the report

Complexity: design (the lead itself)
Depends on: T-I7-01 .. T-I7-05

## Goal

All tasks are on `integration/i7`, the four affected services pass their dev acceptance on the integrated code,
the data over the history are collected, the owner has done the live check, and the report is written.

## Constraints that matter

- A defect found here is a new brief to a worker, not a change by the lead.
- Only the dev acceptance of `market-data`, `strategy-execution`, `gateway`, `web`; no system set, no
  `make acceptance-all`, no prod acceptance, no run of `strategy-management` or `strategy-outcomes`, no general
  `make lint`, `make test`, `make audit`, `make compose-check`, `make contracts` (`design.md`, "Which checks run
  when").
- The whole dev stack runs alone on the host (memory, `design.md`, "Resources").
- Once, by hand, before the acceptance, the cache of every image is warmed by one full run (D-089 item 2).

## Deliverables

1. AC-I7-14 .. AC-I7-18 on the integrated code, one heavy run at a time, with the log paths in the report.
2. AC-I7-19: the whole dev stack in replay mode with `market-structure`, a run started, the lead's own check that
   markers of the three timeframes reached the page, then the message to the owner with the address, the account
   and what to look at; the owner's verdict recorded.
3. `reports/i7-summary.md`, `reports/i7-resources.md`, `reports/i7-findings.md`, `reports/i7-pushes.md` as
   `acceptance.md` ("Iteration report") says.
4. The state file and the plan updated; the cleanup of temporary data (`AGENTS.md`, "Completing an iteration");
   the records merged into `main` after the owner's acceptance.

## Verification

- The checks as written in `acceptance.md`.
- The report lists every CI failure and manual re-run (D-069); the findings file has the column of consequences.
