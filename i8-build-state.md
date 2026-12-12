# Iteration 8 build state
Lead: Claude Sonnet 5.5   Branches: `integration/i8` (code, worktree `../ta-worktrees/i8-int`), `records/i8` (records, main copy)   Updated: 2026-12-12

## Order
Plan: `plans/lead-i8.md`. Briefs: `plans/briefs/T-I8-*.md`, `_common-i8.md`. Logs `/tmp/ta-i8/<brief>/`. Worktrees
`../ta-worktrees/<brief>`. Decision logs `reports/i8/<brief>/`; incidents `reports/i8/incidents.md`.

## Status
All tasks merged into integration/i8 (1d0c7cc, push CI green). T-I8-08 done: AC-I8-20 and 21 PASS. Reports written
(`reports/i8-summary.md`, `-resources.md`, `-findings.md`, `T-I8-08.md`). Waiting for the owner's acceptance.

## Background
Load and usage monitors: stopped at this milestone. Collector `LOAD_TAG=i8` (pid 1732) runs.

## Next step
After the owner's acceptance and the word to merge: PR integration/i8 -> main, records/i8 -> main (green CI each);
cleanup by AGENTS "Completing an iteration" (worktrees `../ta-worktrees/*` of i8, local task branches, collector stays
as the tool says); ask to delete the old secret files (findings 7). No message to the documentation session.
