# Iteration 8 build state
Lead: Claude Sonnet 5.5   Branches: `integration/i8` (code, worktree `../ta-worktrees/i8-int`), `records/i8` (records, main copy)   Updated: 2026-12-12

## Order
Plan: `plans/lead-i8.md`. Briefs: `plans/briefs/T-I8-*.md`, `_common-i8.md`. Logs `/tmp/ta-i8/<brief>/`. Worktrees
`../ta-worktrees/<brief>`. Decision logs `reports/i8/<brief>/`; incidents `reports/i8/incidents.md`.

## Status
T-I8-00 DONE: d7ac7e0 pushed to integration/i8 (contracts 0, selftest 76 passed). Push CI of d7ac7e0 not read yet.
No worker started.

## Background
Collector `LOAD_TAG=i8` (pid 1732) runs. The planning session stopped its two monitors: start
`make load-wait-critical` and `make usage-wait-stop` (logs `/tmp/ta-i8/lead/`).

## Owner
Log directories and `secrets/work/` agreed. Bot files after T-I8-02 is merged.

## Next step
Start the trackers' monitors, read the push CI of d7ac7e0, `make usage-check`, start T-I8-01-1 (then T-I8-06-1 and
T-I8-07-1) with `model: sonnet`. Only T-I8-06-V runs on Haiku (trial, plan "Trial of a cheaper verifier").
