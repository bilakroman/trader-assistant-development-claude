# Plan lead-i4
Agent: lead, Claude Sonnet 5.5   Started: 2026-11-27   Branch: integration/i4

## Context collected
Package packages/i4 of the documentation repository (main 88443fb, 1.3.0, approved 2026-11-27): README, AGENTS.md,
design.md, acceptance.md, tasks T-I4-01..10 read. `main` of the development repository holds accepted iteration 3
(1d1aef8). i3 lead state (`i3-build-state.md`) closed. Host: 6 cores, 5 GiB RAM, 15 GB free disk.

## Steps
- [x] 1. Branch `integration/i4` from main, package copied, `make contracts` 0 - done 2026-11-27 (5ef65b4)
- [x] 2. done 2026-11-27, PR 42 merged; (2a done 2026-11-27: T-I4-07a, owner decision on CR-T-I4-01-1, PR 44 merged) T-I4-01 worker (CI cache), verifying agent, CI green, scratch branch with broken build, merge
- [x] 3. done 2026-11-27 (PR 45, 46; fix T-I4-02a PR 47); T-I4-02 and T-I4-03 workers (02 needs the cache: first real miss on PHP lock files), verify, merge
- [x] 4. done 2026-11-27 (PR 48; fix T-I4-04a PR 49); T-I4-04 harness + strategy-outcomes set (agent that wrote no services), verify, merge
- [x] 5. done 2026-11-29 (PR 50; T-I4-05b PR 57, CR-T-I4-05-1); T-I4-05 move of the remaining checks, one step per set, fresh worker per cycle, verify, merge
- [x] 6. done 2026-11-29 (acceptance-all 36df5db, system re-run 31/31 after removing the local branch with the gitleaks false positive); Gate "Split accepted": `make acceptance-all` on i3 services, CATALOG complete, durations recorded
- [x] 7. T-I4-06..09 (06+09 parallel to 07+08 under the lock), verify, merge - done 2026-11-30; PR 58..61; T-I4-06 finished by the lead (7d usage 90 %)
- [x] 8. T-I4-10 integration, complete run, reports i4-summary / i4-resources - done 2026-11-30; PR 62, 63; AC-I3-09 deferred (CR-T-I4-10-3)
- [x] 9. Owner AC-I4-16, then merge `integration/i4` into `main`; record results in the documentation repository - done 2026-11-30; accepted, PR 65 merged; recording by the documentation session from the reports in main, on the owner's instruction

## Deviations
2a. T-I4-07a added (Timeframe accepts M3 before the gate): contract set 1.3.0 made the base red; owner decision on CR-T-I4-01-1.
3a. T-I4-02a (lead fix of deploy/wait-ready.sh): NC-I3-01 race found by the T-I4-02 verifier; T-I4-02 accepted with that failure judged unrelated.
4a. T-I4-04a (lead fix of tools/stack guard pattern, CR-T-I4-04-1). AC-I4-15: owner decision CR-T-I4-10-1 (acceptance lint stays in set runs, not in make lint or CI).
6a. Gate: system set re-run alone, not a second acceptance-all: the only failure was AC-I2-14 on a commit outside integration/i4 reachable from a local branch.
