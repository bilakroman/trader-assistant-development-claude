# Iteration 9 build state
Lead: Claude Sonnet 5.5   Branches: `integration/i9` (code, worktree `../ta-worktrees/i9-int`), `records/i9` (records, main
copy)   Updated: 2026-12-14

## Order
Plan: `plans/lead-i9.md`. Briefs: `plans/briefs/T-I9-*.md`, `_common-i9.md`. Logs `/tmp/ta-i9/<brief>/`. Worktrees
`../ta-worktrees/<brief>`. Decision logs `reports/i9/<brief>/`; incidents `reports/i9/incidents.md`; findings
`reports/i9-findings.md`; push log `reports/i9-pushes.md`.

## Status
T-I9-00 done. No worker started. Load collector runs (tag `i9`); the monitors belong to the planning session.

## Next step
1. Start `make load-wait-critical` and `make usage-wait-stop` in the background; `make load-collector-status`;
   `make usage-check`.
2. Plan, step 2: start T-I9-01-1, T-I9-03-1, T-I9-04-1 (Sonnet, each told to read its brief).
