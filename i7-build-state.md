# Iteration 7 build state
Lead: Claude Opus 5.5   Branches: `integration/i7` (code, worktree `../ta-worktrees/i7-int`), `records/i7` (records, main working copy)   Updated: 2026-12-10

## Order
Plan: `plans/lead-i7.md` (order table, traceability, decisions, checklist). Briefs: `plans/briefs/T-I7-*.md`,
`_common-i7.md`, `T-I7-03-vocabulary.md`. Logs: `/tmp/ta-i7/<brief>/`. Worktrees: `../ta-worktrees/<brief>`.
Wave 1 (together): T-I7-01-1, 01-2, 02-1, 03-1, 03-2, 04-1, 05-1, 05-2. Then: merge 01-1 (registry) before two agents
use the dev stack; 02-2 after 02-1 and CR-T-I7-00-1; owner approves sets 1-6, 10 -> 03-3; 04-2 after 03-2 + 04-1;
04-3 (sets 7-9, AC-I7-08); 05-3 after 05-1, 05-2; verifiers; T-I7-06.

## Background
Collector `LOAD_TAG=i7` (pid 1766) keeps running. Lead session 2 (from 13:12): `make load-wait-critical` (log `/tmp/ta-i7/lead/load-wait.log`) and `make usage-wait-stop` (`/tmp/ta-i7/lead/usage-wait.log`) in the background.

## Status
| Brief | Status | Branch / PR | Notes |
| --- | --- | --- | --- |
| T-I7-00 | DONE: tooling, prototype, catalogue rows (b08948b, CI 48493389347 green), AC-I7-16 exit 0, plan, briefs | records/i7, integration/i7 | finding 1 (self-test pin) -> CR-T-I7-00-1 to the owner |
| T-I7-01-2 | DONE: default tag `dev`; lint-tools 0, test-tools 83 passed (worker); lead ran AC-I7-04 real check in `/tmp/ta-i7/T-I7-01-2/mon` (dev, i7 file names), main collector untouched; sweep clean (only own pipe) | task/T-I7-01-2 764866b local | goes into PR `task/T-I7-01` with 01-1; verifier T-I7-01-V after 01-1 |
| T-I7-05-1 | DONE: strategy_events matched by instrument (deliveryKey), a connection once; lint 0, test 272 passed, boundaries 0 (worker); lead reviewed the diff (7 files, domain only); sweep 0 | task/T-I7-05-1 8416dfb local | PR `task/T-I7-05` with 05-2; set checks 05-3 |
| T-I7-05-2 | DONE: MarkerActions, label `<text> (<TF>)`, selectors `marker-texts`, `marker-timeframes`; lint/test (304)/boundaries 0 (worker); lead: existing acceptance reads only the count of `marker-labels`; sweep 0 | task/T-I7-05-2 b4323d2 local | merged with 05-1 into task/T-I7-05 792e012 (worktree ../ta-worktrees/T-I7-05) |
| T-I7-01-1 | DONE: registry (`devstack/registry.py`, `make dev-leave`, AGENT/AGENT_PID), lint-tools 0, test-tools stack 112 (worker), real check in ta-dev passed (worker); deviations: a held dependency is refused too, dev-down refused while others hold (accepted: protects the bind mounts of the holder); lead swept a leftover probe waiter (KILL=1, finding 3) | task/T-I7-01-1 5c6cb34 local | merged with 01-2 into task/T-I7-01 9bc4341 (worktree ../ta-worktrees/T-I7-01); verifier T-I7-01-V running |
| T-I7-01-V | PASS (lint-tools 0, test-tools stack 112 + load-monitor 77, real check ta-dev, sweep 0); PR #88 CI 48496098325 green, MERGED as d76361b; push CI 48496426479 green | task/T-I7-01 c1578c8 | merge after green |
| T-I7-02-1 | DONE without code fix: the line is written; lost only by `docker logs` under gelf without a UDP listener (dev stack without observability) -> CR-T-I7-02-1 to the owner; test `integration/start_line_test.go`; lint/test/boundaries 0; sweep 0 | task/T-I7-02-1 b1db58d local | finding 4 (pre-existing integration failure) |
| T-I7-03-2 | DONE (worker): `domain/market_structure/`, lint 0 (mypy 117 files), test 375 passed (99 new), boundaries 0, sweep 0; 12 readings reviewed 2026-12-10: vocabulary "Readings decided" (owner: MS-11 as module, equal price moves the minute, int markers of M5/M3 hidden with storage) | task/T-I7-03-2 5305506 local | resume DONE cc45d80: int markers hidden, lint 0, test 377, boundaries 0, sweep 0 (test asserts only that an int hide appears; exact ids by set 10 in 03-3) |
| T-I7-03-1 | DONE f6d0869 pushed: sets 01-06, 10 (README with SVG and step table each), self-check test_sets_data.py; lint 0, test 325, boundaries 0, sweep 0 (lead). Set 6 threshold 50 confirmed by the lead (test-context: 50 belongs to the original scheme). Lead sampled set 05: consistent with the rules and readings 5, 6 | task/T-I7-03-1 | SENT TO THE OWNER for approval 2026-12-10 ~13:50 |
| T-I7-04-1 | DONE: lint 0, test 359 passed, boundaries 0, integration 14 passed 2 skipped (outage phases), ta-test cleaned; no code change; sweep 0 (lead) | task/T-I7-04-1 0c2f3a9 pushed | verifier, then base of task/T-I7-04 with 03-2 |
| T-I7-05-3 | PARTIAL (c3a23f3 pushed): AC-I7-12, 13, NC-I7-01 written, stub control, selftest 75/1 (known pin), lint 0; dev runs not started (finding 8) -> lead runs gateway+web (`/tmp/ta-i7/T-I7-05-3/result.txt`). Was: RUNNING (Sonnet, new worker 13:14): CR-T-I7-05-3-1 (stub cannot play marker actions) decided by the lead: option 1, write set + `tests/acceptance/stubs/**`, `acceptance/webset.py`, stub self-tests | task/T-I7-05-3 a29f1e6 | |
| T-I7-02-3 | DONE: log driver `local` for all 18 services in `deploy/compose.dev.yaml` (`!override`), dev-up preflight refuses another driver; lint-tools 0, test-tools 114; real check 148 s no gaps; compose.yaml unchanged; sweep 0. Trade-off: dev logs do not reach Loki (told the owner) | task/T-I7-02-3 e35a2b6 | merged with 02-1 into task/T-I7-02 322f539 |
| T-I7-02-2 | DONE 5ece7a0 pushed: AC-I3-02 split (behaviour + prod), AC-I7-01 test + host op `market-data-log` (+ journal-blocks row, approved), pin 1.4.0; selftest 76 passed 0 failed; dev market-data 29 PASS 0 FAIL (AC-I2-14 passed here: supports finding 10 being environmental); sweep 0 (lead); finding 12 | task/T-I7-02-2 | verifier T-I7-02-V, then merge into task/T-I7-02, PR |
| T-I7-04-2 | PARTIAL, handed back at 88 % (3a95e23 pushed, sweep 0): domain run, warm-up from M1, live supervision, MS-34 log, settings, catalog, README, memory script; 534 unit passed on df0dc99, boundaries 0; next steps in its plan "Hand-back" and brief "Continuation" | task/T-I7-04-2 | continue with a fresh Opus after 18:00 |

| T-I7-04-2 | DONE (Sonnet continuation, 4a9e158): lint/boundaries 0, test 536, integration 14 passed 2 skipped; 30-day memory peak 2.1 MiB, warm-up 9.1 s synthetic; deviations accepted (H1 from M1, drafts by minute) | task/T-I7-04-2 | leftover ta-test stack removed by the lead (finding) |
| T-I7-02-V | PASS (selftest 76, market-data dev 29 PASS, compose.yaml unchanged) ac26436 | task/T-I7-02-2 | next: merge into task/T-I7-02, PR |
| T-I7-03-3 | DONE d8258f9 (not pushed): sets 1-6, 10 all pass at first run, no module fix; lint 0, test 592, boundaries 0 | task/T-I7-03-3 | lead: check the diff touches only the test + sets copy |

| T-I7-05-3 | DONE 13dddc2 (not pushed): web dev run PASS (AC-I7-13, NC-I7-01), gateway dev run PASS after AC-I3-11 was moved to 1.4.0 routing (instrument only; deviation, lead-planned); finding 10 did not recur | task/T-I7-05-3 | verifier, then PR task/T-I7-05 |

| T-I7-04-V | PASS (lint/boundaries 0, test 592, integration 14/2, demo strategies untouched) 110552b | task/T-I7-04 | PR after 04-3 |
| PR #89 task/T-I7-02 | MERGED 291c5da, PR CI 48625965419 and push CI 48627408474 green | task/T-I7-02 | |
| T-I7-05-V, PR #90 task/T-I7-05 | PASS (gateway 272, web 304, dev gateway 23/0, web 26/0); PR CI 48629840996 green, MERGED; push run pending | task/T-I7-05 | finding: dev runs of gateway/web in a fresh worktree need `dist` (prebuild.sh) |
| T-I7-04-3 stage A | DONE e9304e0 (local): sets 7, 8, 9; sent to the owner; owner APPROVED sets 7-9 (evening); stage B started with a fresh Sonnet | task/T-I7-04-3 | |

| T-I7-04-3, T-I7-04-V2, PR #91 task/T-I7-04 | DONE/PASS (test 604, selftest 76/0, dev strategy-execution 18/0); PR CI 48643933961 green, MERGED 84d2c8f | task/T-I7-04 | next: T-I7-06 (AC-I7-14, 15, 17, 18, 19), reports i7-summary/resources/findings |

| T-I7-06 AC-I7-14 | PASS on integration/i7 84d2c8f (runner T-I7-06-1): market-data 30 PASS 12m14s, strategy-execution 19 PASS 16m33s, gateway 24 PASS 6m55s, web 27 PASS 13m42s (PASS-line counts incl. one extra line); push CI of PR #91 success | | |
| T-I7-06 AC-I7-17 | PASS: `git diff origin/main origin/integration/i7 -- services/strategy-management services/strategy-outcomes deploy/compose.yaml` empty | | |

## Open questions to the owner
- CR-T-I7-02-1: DECIDED by the owner 2026-12-10: widen TD-10, fix the dev stack's logging now: brief T-I7-02-3 (Sonnet; deploy/compose.dev.yaml, deploy/dev/**, tools/stack/**; deploy/compose.yaml unchanged). `TestMarketDataHistoryStreamRulesAndRestart` -> technical debt (re-check and fix), not this iteration.
- CR-T-I7-00-1: DECIDED by the owner 2026-12-10: `tests/acceptance/selftest/test_contracts.py` (pin and docstring to 1.4.0, nothing else) goes into the write set of brief T-I7-02-2 (to be written in the new session).
- Later: approval of the expected markups of sets 1-6, 10 and 7-9.

## Next step
2026-12-11: lead (Sonnet) did the real runs itself at the owner's word ("сделай все сам"). App account `trader` created by the lead with a random password in `~/.claude/ta-dev/app_password.txt` (outside the repo). EURUSD imported (695513 candles, 2025-01-01 .. 2026-11-13) into ta-dev; whole dev stack runs from worktree ../ta-worktrees/i7-int (84d2c8f), page http://127.0.0.1:15580/.
AC-I7-15 PASS: whole period at REPLAY_CANDLES_PER_SECOND=0, run 486970de, strategy-execution peak 189.4 MiB of 384, 0 restarts, no OOM (samples /tmp/ta-i7/lead/mem.log). 37576 events, kept in /tmp/ta-i7/lead/events-speed0.json (per timeframe, create counts: H1 level 330 / ext 600 / cand 330; M5 level 2961 / ext 1318 / cand 1656; M3 level 4935 / ext 1773 / cand 2366).
Finding: strategy-execution exposes no counters or logs of missed/late versions or recoveries, so AC-I7-18 can only compare event sets of speed 0 and 5.
AC-I7-19 waiting: run a49ef250 live at speed 5 from 2025-02-03T00:00Z; markers of H1, M5, M3 are in the stored events (page/WebSocket not checked by the lead). Owner's verdict pending.
Left: owner verdict; speed-5 vs speed-0 event comparison; reports/i7-summary.md, i7-resources.md, i7-findings.md (+ earlier list: leftover ta-test stack after 04-2, dist prebuild in fresh worktree, dev-set-password; dev-up preflight counts the running stack, so a restart of one service needs compose directly); merge records into main; plan step 9; stop ta-dev at the end.
After a reboot: `LOAD_TAG=i7 make load-collector-start`, `make load-wait-critical`, `make usage-wait-stop` (logs /tmp/ta-i7/lead/).
2026-12-11 owner verdict AC-I7-19: markers correct under the current logic, remarks -> change-requests/CR-T-I7-06-1.md: (1) chart shows H1 markers on every timeframe, M5 and M3 only on their own (web only, in i7 after the documentation repo amends ws-protocol 'Placement'); (2) lows under the candle via new field details.marker_side, contract 1.5.0, separate iteration through the documentation repo. Waiting for the amended package; then a Sonnet brief for web.
2026-12-11 owner decision: item 1 of CR-T-I7-06-1 is fixed as a requirement of i7 and goes to work now without waiting for the documentation repo (brief plans/briefs/T-I7-06-2.md, Sonnet worker, branch task/T-I7-06-2); ws-protocol 'Placement' wording is for the documentation repo to amend. Item 2 stays for a separate iteration. After the worker: verify, PR to integration/i7, owner repeats AC-I7-19.
2026-12-11 T-I7-06-2 merged (PR #92, 5a529ee; lint/test/boundaries web green, CI green). acceptance-dev web on it: 12 pass / 14 fail, because the protected checks expect all markers on every chart timeframe -> change-requests/CR-T-I7-06-2.md (documentation repo). Next: stack up for the owner's repeat of AC-I7-19 (port 15580, account trader), then AC-I7-18 speed-5 comparison, reports.
2026-12-11 owner confirmed the repeat of AC-I7-19 (doubts about the markup go outside the iteration). ta-dev stopped (volumes with the EURUSD import kept). Reports i7-summary, i7-resources, i7-findings written. Left: the owner's acceptance of the iteration, then merge of records/i7 into main.
2026-12-11 owner ACCEPTED iteration 7 (open: AC-I7-18 incomplete, web set 12/26 by CR-T-I7-06-2, lows under the candle in a separate iteration). integration/i7 merged into records/i7; PR records/i7 -> main in progress; cleanup after the merge.
