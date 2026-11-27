# Plan lead-i3
Agent: lead (main session)   Started: 2026-11-20   Branch: integration/i3

## Context collected
- Package 1.2.0 (docs commit fb5759d), `i3-build-state.md`, task files T-I3-01..08, owner conditions on disk (5 GB floor, delete nothing without asking) and load (<= 4, peaks 5).
- 2026-11-24: the VM hung. After reboot: integration/i3 at ac1e8f4 (T-I3-01..06 merged), T-I3-07 worker branch pushed at 58d409e with an uncommitted compose.acceptance.yaml change, ta-test-07 half started (infrastructure healthy, app containers only created). Disk 14 GB free, load 0.5.

## Steps
- [x] 1. T-I3-01..05 workers, verification, merge - done 2026-11-20..22; notes in i3-build-state.md
- [x] 2. T-I3-06 integration worker, verification, merge (PR 33) - done 2026-11-23
- [x] 3. Add the plan rule to AGENTS.md - done 2026-11-24; note: AGENTS.md is protected, changed on the owner's direct instruction; the documentation repository must receive the same change
- [x] 4a. Resume T-I3-07 worker - done 2026-11-24; PR 34 (PARTIAL: fast set passes only with a locally patched gateway; AC-I3-01 clean-test assertion skipped by design)
- [x] 4b. (PR 35 merged 2026-11-24; web rewind not reproduced, to recheck with AC-I3-09) Fix worker T-I3-08-fix (gateway histdata source, web rewind, make up hint, Makefile regression target) - launched 2026-11-24
- [x] 4c. PR 34 and PR 35 merged on green CI
- [x] 4d. PR 36 merged; final `make acceptance` PASS (1927 s) and `make acceptance-regression` PASS (5833 s), 2026-11-24
- [x] 4e. AC-I3-19 on ONE real file (EURUSD, ~/mac/histdata/merged, HISTDATA_INSTRUMENTS=EURUSD), project ta-test-19, 300 s replay at default speed with demo-h1-direction; owner waived time/memory thresholds (record only); scripts /tmp/ta-lead/ac19.mk, ac19-run.sh; deviation: one file instead of seven, by owner instruction
- [x] 5. T-I3-08: fix defects, AC-I3-19 on real files, AC-I3-18 review, full `make acceptance` and `make acceptance-regression` from clean state, reports/i3-summary.md and reports/i3-resources.md
- [x] 6. (AC-I3-17 confirmed by the owner 2026-11-24; secrets rotated) Ask the owner for AC-I3-17; rotate secrets with the owner; no merge to main before acceptance

## Deviations
- Fast set takes ~65 min against the 15 min target (make lint alone ~10 min): review cuts in T-I3-08.
- design-i3.md `BUY n/12` ambiguity: owner confirmed 2026-11-24 the quotient reading (`BUY 1`, `BUY 2`); no code change; the wording is to be clarified in the documentation repository.

## State at the owner's VM restart (2026-11-24)
- integration/i3 head contains everything (PR 28-36 merged, reports/i3-summary.md, reports/i3-resources.md). `main` untouched.
- All test projects stopped or removed (`ta-test` stopped with volumes, `ta-test-19` removed); working project `trader-assistant` untouched (volumes of iteration 2 present, no deploy/.env).
- NEXT (step 6): owner acceptance AC-I3-17. Waiting for the owner to confirm (1) the working volumes of iteration 2 may be destroyed and (2) secret rotation now. Then: `make clean`, `make secrets`, `make set-password`, `cp deploy/.env.replay.example deploy/.env` with HISTDATA_DIR=/home/roman/mac/histdata/merged, `make import-histdata`, `make up`; owner checks (a) replay on real files, (b) five strategies via DEFAULT_STRATEGY_ID, (c) axis time zone with REPLAY_START_TIME 2025-01-15T00:00:00Z and 2025-07-15T00:00:00Z.
- After acceptance: merge integration/i3 into main only on the owner's word.
- Resume rule (AGENTS.md Working method 1-3): read this file and i3-build-state.md, check `docker ps -a`, `df -h /`, `git status`, `gh auth status` (the token was invalid after the previous crash).

- 2026-11-24 AC-I3-17 accepted by the owner (a, b, c). Working stack left running in replay mode, DEFAULT_STRATEGY_ID=every-fifth-candle, REPLAY_START_TIME empty. Remaining: merge integration/i3 into main only on the owner's word.
- 2026-11-27 closing: owner asked to record the iteration results as a mandatory step (AGENTS.md 'Completing an iteration', D-063 in the documentation repository); build state, plan and summary completed; documentation repository updated (plan.md, i3/results.md, change requests, D-063); merged local branches deleted (local only); test project ta-test removed by `make clean-test` (the acceptance suite starts with `clean`, so its containers and volumes are not reused; the images stay).
