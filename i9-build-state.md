# Iteration 9 build state
Lead: Claude Sonnet 5.5   Branches: `integration/i9` (code, worktree `../ta-worktrees/i9-int`), `records/i9` (records, main
copy)   Updated: 2026-12-14

## Order
Plan: `plans/lead-i9.md`. Briefs: `plans/briefs/T-I9-*.md`, `_common-i9.md`. Logs `/tmp/ta-i9/<brief>/`. Worktrees
`../ta-worktrees/<brief>`. Decision logs `reports/i9/<brief>/`; incidents `reports/i9/incidents.md`; findings
`reports/i9-findings.md`; push log `reports/i9-pushes.md`.

## Status (PAUSED at 92 % of the 5 h limit; reset 16:50 CET, work goes on 16:55)
T-I9-00 done. T-I9-01 (PR 104), T-I9-02 (PR 105) merged into `integration/i9` (b3f241d). Not merged: 03-1
(`task/T-I9-03-1`), 03-2 (cc177a9, includes 03-1), 04-1, 04-2 (includes 04-1; dev run in progress, agent a650b6e...),
04-2 done: 3cec151, dev acceptance of `strategy-execution` 21 passed; records moved.
05-1 (5b19960, includes the web fix of AC-I9-17b), 05-2 (d9c6dc1, has 05-1 only up to 460e6d7). All branches local.
Records of 05-1's follow-up: findings 8; its report addition is in the lead's context only: unknown
`details.timeframe` now drawn everywhere (`MarkerVisibility`, `Timeframe.isKnown`), test-web 382 passed.

## Next step (heavy runs one at a time; `make usage-check` before each)
1. (done) 04-2.
2. 03-2: `make dev-up SERVICES=market-data` in its worktree, `dev-leave`, `acceptance-dev SERVICE=market-data`.
3. 05-2: a **fresh** worker (the old one is at 240k): merge `task/T-I9-05-1`, dev-up gateway web, acceptance-dev
   gateway, then web. Note: `acceptance/restroutes.py` is changed by both 03-2 and 05-2.
4. 03-V, 04-V, 05-V; PR and merge 03, 04, 05 one at a time (CI wait: `wait-for ci-run`). Then T-I9-06.
Owner decided finding 7: update only `cross-spawn` in `services/gateway/package-lock.json` (`npm update cross-spawn --package-lock-only`, to 7.1.2; `tar` stays), a separate commit in the T-I9-05 pull request, checked by `lint-gateway`, `test-gateway` and the gateway dev acceptance. `tar`: tech debt for 2026-12-21 (findings 7).
