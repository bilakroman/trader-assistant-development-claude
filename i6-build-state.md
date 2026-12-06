# Iteration 6 build state
Lead: Claude Sonnet 5.5   Branch: integration/i6 (records on `records/i6`)   Updated: 2026-12-06

## Order
Plan: `plans/lead-i6.md` (order table, traceability, checklist). Briefs: `plans/briefs/T-I6-0*-*.md`. Logs: `/tmp/ta-i6/<brief>/`. Worktrees: `../ta-worktrees/<brief>`.
1. TD-7 (all accepted and merged first): T-I6-01-1 (opus) together with T-I6-01-2 (sonnet) -> T-I6-01-3 (sonnet) -> T-I6-01-4 (opus, the real runs, PR `task/T-I6-01`) -> T-I6-01-V -> merge.
2. TD-6 wave 1: T-I6-02-1 (opus) together with T-I6-03-1 (opus). Wave 2: T-I6-02-2, T-I6-02-3, T-I6-03-2 together. Wave 3: T-I6-02-4 (whole stack once, alone) with T-I6-03-3. Wave 4: T-I6-03-4 (the dev run) -> verifiers T-I6-02-V, T-I6-03-V -> merge PRs `task/T-I6-02`, `task/T-I6-03` one at a time.
3. T-I6-04 (lead): AC-I6-16, remaining real runs, reports, owner acceptance, records into `main`.
Service set of AC-I6-01 .. 06 and AC-I6-15: `strategy-outcomes` (no AC-I3-09). Before each heavy job: `make usage-check`, `df -h .` (>= 5 GB), load below 5.

## Status
| Brief | Status | Branch / PR | Notes |
| --- | --- | --- | --- |
| T-I6-00 | DONE (plan, 15 briefs, findings, push log, state) | records/i6 | collector `LOAD_TAG=i6` (restarted, default tag is i5), monitor and usage-wait-stop running in the background (logs in the session scratchpad); owner reads `plans/lead-i6.md` |
| T-I6-01-1 | DONE, lead re-ran acceptance-selftest: 58 passed, exit 0; commits a658a4d 827c1eb local | task/T-I6-01-1 | merged locally with -2 into task/T-I6-01 (worktree ../ta-worktrees/T-I6-01) |
| T-I6-01-2 | DONE, lead re-ran test-tools: exit 0 (run-times 21 passed); commit e766cfe local, not pushed | task/T-I6-01-2 | |
| T-I6-01-3 | DONE, lead re-ran test-tools: exit 0 (run-times 77 passed); commit f7d4129 on task/T-I6-01, not pushed | task/T-I6-01 | |
| T-I6-01-4 | PARTIAL: runs a, b ok; c (SIGINT) failed NC-I6-01 (finding 5); d, push, PR not done. Commit c6731da (README) local | task/T-I6-01 | |
| T-I6-01-5 | DONE, lead re-ran acceptance-selftest (59 passed); commit b5a7c45 local | task/T-I6-01 | next: resume 01-4 for c, d, PR |
| T-I6-01-4 | DONE: AC-I6-01..06, NC-I6-01, 02 pass; PR #82 open, CI 47655439867 green (lead confirmed via gh) | task/T-I6-01 | |
| T-I6-01-6 | DONE, lead re-ran test-tools exit 0; commit 7c88c9c local | task/T-I6-01 | 01-4 resumed: NC-I6-02 recheck, push, PR, CI |
| T-I6-01-V | PASS (lint-tools, test-tools 77, selftest 59, sets diff empty, no ta-test*). PR #82 MERGED as 87e431e; push CI 47656041198 green | task/T-I6-01 | next: TD-6 wave 1 after push CI is green |
| T-I6-02-1 | DONE, lead re-ran lint-tools, test-tools: exit 0 (stack 50 passed); commit aaaf710 local; branch task/T-I6-02 = it | task/T-I6-02-1 | |
| T-I6-03-2 | DONE, lead re-ran lint-tools, test-tools, compose-check: exit 0; commit 4223fdf local (service mode skips the volume/network name rule: accepted) | task/T-I6-03-2 | |
| T-I6-02-3 | DONE, lead re-ran lint-tools, test-tools: exit 0 (stack 57 passed); commit 33df405 local; open points (dev-apply target, dist prebuild) added to brief 02-4 as A1-A4 | task/T-I6-02-3 | |
| T-I6-02-2 | DONE, lead re-ran lint-tools, test-tools: exit 0; commits 363138b 08dbd4a; task/T-I6-02 now = 02-1 + 02-2 + 02-3 merged (worktree ../ta-worktrees/T-I6-02), tools tests 66 passed | task/T-I6-02-2 | |
| T-I6-02-4 | DONE: AC-I6-07..11, 17, NC-I6-03 pass (worker); PR #83 open, CI 47669432408 green (lead confirmed head a4441de) | task/T-I6-02 | |
| T-I6-02-V | PASS (lint-tools, selftest, 3 services lint/test/boundaries, deploy diff, guards). PR #83 MERGED as f9be894; push CI 47671076778 green | task/T-I6-02 | next: T-I6-03-4 after push CI green |
| T-I6-03-3 | DONE, lead re-ran acceptance-selftest (70 passed); real run strategy-outcomes PASS 163 s by worker; commit on task/T-I6-03-3 local | task/T-I6-03-3 | |
| T-I6-02-4, -V | not started | | |
| T-I6-03-1 | DONE, lead re-ran acceptance-selftest (64 passed, catalog complete); commit 525c251 local | task/T-I6-03-1 | waits for wave 2 |
| T-I6-03-4 | DONE: AC-I6-12..15, NC-I6-04, 05 pass; dev run strategy-outcomes PASS 155 s; PR #84 open, CI 47672897954 green (lead confirmed head c9e3cf9) | task/T-I6-03 | |
| T-I6-03-V | PASS (lint-tools, test-tools, selftest 77, compose-check, no assertion changed, dev run files). PR #84 MERGED as 1dbb54a; push CI 47673462795 green | task/T-I6-03 | next: T-I6-04 |
| T-I6-04 | DONE (lead): AC-I6-16 (2), set run PASS 267 s, dev run PASS 177 s, AC-I6-06; reports written; worktrees ../ta-worktrees/T-I6-04-main, -int added | records/i6 | waits for owner acceptance |

Open items: disk 9.4 GB free (83 %); findings 1-3 in `reports/i6-findings.md`.

## Next step
Iteration 6 is FINISHED (owner accepted 2026-12-06). Records and code are in `main` (PR #86 = 1843f46, push CI 47683685073 green). Cleanup done: `/tmp/ta-i6`, all `T-I6-*` worktrees and local `task/T-I6-*` branches, the usage monitor, the load monitor and the collector stopped; no containers, no test networks; no dangling images. Kept: branches on GitHub; images named by compose, the dev and toolchain images (reusable) and the build cache (not separable into reusable and not); volumes `ta-dev_*`, `trader-assistant_*` and the 11 anonymous ones (owner decision); run history `~/.claude/run-history` and the collector CSV `~/.claude/dev-monitoring/load-2026-12-06-i6.csv` (their own rules). Disk 9.5 GB free. Nothing else is to be done for iteration 6.
