# Iteration 9 build state
Lead: Claude Sonnet 5.5   Branches: `integration/i9` (code, worktree `../ta-worktrees/i9-int`), `records/i9` (records, main
copy)   Updated: 2026-12-14

## Order
Plan: `plans/lead-i9.md`. Briefs: `plans/briefs/T-I9-*.md`, `_common-i9.md`. Logs `/tmp/ta-i9/<brief>/`. Worktrees
`../ta-worktrees/<brief>`. Decision logs `reports/i9/<brief>/`; incidents `reports/i9/incidents.md`; findings
`reports/i9-findings.md`; push log `reports/i9-pushes.md`.

## Status (resumed 16:55; 18:15 CET)
Merged: T-I9-01, T-I9-02 (`integration/i9` b3f241d). All code and acceptance checks done, dev acceptance green on the
task branches: `task/T-I9-03-2` (03), `task/T-I9-04-2` (04), `task/T-I9-05-2` (05, with the `cross-spawn` lock update).
Running: verifier 04-V.

## Next step
03-V (worktree T-I9-03-2), then 05-V (T-I9-05-2), one at a time. Then per task: PR into `integration/i9`, CI by
`wait-for ci-run`, merge, wait for the push run. `tests/acceptance/CATALOG.md` conflicts between the three branches
(merge `origin/integration/i9` into the branch and keep every task's rows). Then T-I9-06.
`usage-wait-stop` and `load-wait-critical` run in the lead session (restart in a new one).
