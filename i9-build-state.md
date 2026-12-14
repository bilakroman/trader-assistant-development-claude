# Iteration 9 build state
Lead: Claude Sonnet 5.5   Branches: `integration/i9` (code, worktree `../ta-worktrees/i9-int`), `records/i9` (records, main
copy)   Updated: 2026-12-14

## Order
Plan: `plans/lead-i9.md`. Briefs: `plans/briefs/T-I9-*.md`, `_common-i9.md`. Logs `/tmp/ta-i9/<brief>/`. Worktrees
`../ta-worktrees/<brief>`. Decision logs `reports/i9/<brief>/`; incidents `reports/i9/incidents.md`; findings
`reports/i9-findings.md`; push log `reports/i9-pushes.md`.

## Status (milestone: integration done, 2026-12-14)
T-I9-01..05 merged into `integration/i9` 1905d83 (PR 104, 105, 106, 107, 108); push runs green. Each task verified by a
separate agent; dev acceptance on the task branches: market-data 37, strategy-execution 21, gateway 26, web 37, all
passed. No worker is running. Findings: `reports/i9-findings.md` 1..11; incidents: `reports/i9/incidents.md`.
Owner decision (finding 7): `cross-spawn` updated in PR 108; `tar` is tech debt for 2026-12-21.

## Next step (new lead session): T-I9-06, `plans/lead-i9.md` step 7
1. Start `make load-wait-critical` and `make usage-wait-stop` in the background; `make load-collector-status`;
   `make usage-check`.
2. Warm-up of the CI cache by one full run: `gh workflow run ci.yaml --ref integration/i9`, awaited by
   `wait-for ci-run`; push log.
3. AC-I9-18: from `../ta-worktrees/i9-int` (at 1905d83), one at a time by a fresh Sonnet worker: for each of
   market-data, strategy-execution, gateway, web run `make dev-up SERVICES=<service>` right before
   `make acceptance-dev SERVICE=<service>` (finding 11: shared image tags can be stale); `make dev-leave`. No
   `make acceptance-*` in another worktree during a run (finding 9).
4. Live check AC-I9-19 with the owner; transcripts into `transcripts/i9` (AC-I9-20); reports
   `reports/i9-summary.md`, `-resources.md`, `-findings.md`; records to `main` after the owner accepts; cleanup.
