# Iteration 8 build state
Lead: Claude Sonnet 5.5   Branches: `integration/i8` (code, worktree `../ta-worktrees/i8-int`), `records/i8` (records, main copy)   Updated: 2026-12-12

## Order
Plan: `plans/lead-i8.md`. Briefs: `plans/briefs/T-I8-*.md`, `_common-i8.md`. Logs `/tmp/ta-i8/<brief>/`. Worktrees
`../ta-worktrees/<brief>`. Decision logs `reports/i8/<brief>/`; incidents `reports/i8/incidents.md`.

## Status
T-I8-00 DONE: d7ac7e0 on integration/i8, push CI green (run 48980002928).
Wave 1 started 14:39 CET: T-I8-01-1, 06-1, 07-1 (Sonnet, background). Waiting for their reports.

## Background
Collector `LOAD_TAG=i8` (pid 1732). Lead monitors `make load-wait-critical`, `make usage-wait-stop`
(logs `/tmp/ta-i8/lead/`); a new session restarts them.

## Owner
Log directories and `secrets/work/` agreed. Bot files after T-I8-02 is merged.

## Next step
On each report: `make wait-sweep DIR=<worktree>`, verifier (T-I8-V; 06 by T-I8-06-V on Haiku), PR into
integration/i8, merge on green (one at a time). Then wave 2: 02-1 (alone on stacks), 06-2, 07-2 write only.
