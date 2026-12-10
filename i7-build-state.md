# Iteration 7 build state
Lead: Claude Opus 5.5   Branches: `integration/i7` (code, worktree `../ta-worktrees/i7-int`), `records/i7` (records, main working copy)   Updated: 2026-12-10

## Order
Plan: `plans/lead-i7.md` (order table, traceability, decisions, checklist). Briefs: `plans/briefs/T-I7-*.md`,
`_common-i7.md`, `T-I7-03-vocabulary.md`. Logs: `/tmp/ta-i7/<brief>/`. Worktrees: `../ta-worktrees/<brief>`.
Wave 1 (together): T-I7-01-1, 01-2, 02-1, 03-1, 03-2, 04-1, 05-1, 05-2. Then: merge 01-1 (registry) before two agents
use the dev stack; 02-2 after 02-1 and CR-T-I7-00-1; owner approves sets 1-6, 10 -> 03-3; 04-2 after 03-2 + 04-1;
04-3 (sets 7-9, AC-I7-08); 05-3 after 05-1, 05-2; verifiers; T-I7-06.

## Background
Collector `LOAD_TAG=i7` (pid 1766) keeps running. The monitors of the first lead session are stopped: the new session starts `make load-wait-critical` and, after the window resets (13:00 CET), `make usage-wait-stop`.

## Status
| Brief | Status | Branch / PR | Notes |
| --- | --- | --- | --- |
| T-I7-00 | DONE: tooling, prototype, catalogue rows (b08948b, CI 48493389347 green), AC-I7-16 exit 0, plan, briefs | records/i7, integration/i7 | finding 1 (self-test pin) -> CR-T-I7-00-1 to the owner |
| T-I7-01-2 | DONE: default tag `dev`; lint-tools 0, test-tools 83 passed (worker); lead ran AC-I7-04 real check in `/tmp/ta-i7/T-I7-01-2/mon` (dev, i7 file names), main collector untouched; sweep clean (only own pipe) | task/T-I7-01-2 764866b local | goes into PR `task/T-I7-01` with 01-1; verifier T-I7-01-V after 01-1 |
| T-I7-05-1 | DONE: strategy_events matched by instrument (deliveryKey), a connection once; lint 0, test 272 passed, boundaries 0 (worker); lead reviewed the diff (7 files, domain only); sweep 0 | task/T-I7-05-1 8416dfb local | PR `task/T-I7-05` with 05-2; set checks 05-3 |
| T-I7-05-2 | DONE: MarkerActions, label `<text> (<TF>)`, selectors `marker-texts`, `marker-timeframes`; lint/test (304)/boundaries 0 (worker); lead: existing acceptance reads only the count of `marker-labels`; sweep 0 | task/T-I7-05-2 b4323d2 local | merged with 05-1 into task/T-I7-05 792e012 (worktree ../ta-worktrees/T-I7-05) |
| T-I7-05-3 | RUNNING (sonnet) | task/T-I7-05-3 from task/T-I7-05 | set checks AC-I7-12, 13, NC-I7-01; dev runs gateway, web |
| T-I7-01-1 | DONE: registry (`devstack/registry.py`, `make dev-leave`, AGENT/AGENT_PID), lint-tools 0, test-tools stack 112 (worker), real check in ta-dev passed (worker); deviations: a held dependency is refused too, dev-down refused while others hold (accepted: protects the bind mounts of the holder); lead swept a leftover probe waiter (KILL=1, finding 3) | task/T-I7-01-1 5c6cb34 local | merged with 01-2 into task/T-I7-01 9bc4341 (worktree ../ta-worktrees/T-I7-01); verifier T-I7-01-V running |
| T-I7-01-V | PASS (lint-tools 0, test-tools stack 112 + load-monitor 77, real check ta-dev, sweep 0); PR #88 CI 48496098325 green, MERGED as d76361b; push CI 48496426479 green | task/T-I7-01 c1578c8 | merge after green |
| T-I7-02-1 | DONE without code fix: the line is written; lost only by `docker logs` under gelf without a UDP listener (dev stack without observability) -> CR-T-I7-02-1 to the owner; test `integration/start_line_test.go`; lint/test/boundaries 0; sweep 0 | task/T-I7-02-1 b1db58d local | finding 4 (pre-existing integration failure) |
| T-I7-03-2 | DONE (worker): `domain/market_structure/`, lint 0 (mypy 117 files), test 375 passed (99 new), boundaries 0, sweep 0; 9 readings of unclear rules in its report (order of liquidity changes, erasing order, MS-12 origin, ATR simple mean, markers) | task/T-I7-03-2 5305506 local | lead review of the readings PENDING; then sets must match them or the module changes |
| T-I7-03-1 | STOPPED at PAUSE (90 %): only the plan committed (b8a4e38), no set files in the worktree | task/T-I7-03-1 | resume by SendMessage to the stopped agent (context kept) or a new worker; give it the 9 readings of 03-2 only after the lead decides them (no: the sets derive from rules, not from the module; the lead decides the rules and tells both) |
| T-I7-04-1 | STOPPED at PAUSE: code committed (e356c92, 4705141), plan says steps 1-5 done, `reports/T-I7-04-1.md` untracked | task/T-I7-04-1 09cefb6 | resume: finish verification and report |
| T-I7-05-3 | STOPPED at PAUSE: AC-I7-12 test committed (a29f1e6), `sets/gateway/test_c_timeframes.py` modified; its acceptance run of gateway was cut; lead removed the orphan stacks `ta-test-gateway` and `ta-test` (`make clean-test`) | task/T-I7-05-3 | resume: AC-I7-13, NC-I7-01, the dev runs |

## Open questions to the owner
- CR-T-I7-02-1: DECIDED by the owner 2026-12-10: widen TD-10, fix the dev stack's logging now: brief T-I7-02-3 (Sonnet; deploy/compose.dev.yaml, deploy/dev/**, tools/stack/**; deploy/compose.yaml unchanged). `TestMarketDataHistoryStreamRulesAndRestart` -> technical debt (re-check and fix), not this iteration.
- CR-T-I7-00-1: DECIDED by the owner 2026-12-10: `tests/acceptance/selftest/test_contracts.py` (pin and docstring to 1.4.0, nothing else) goes into the write set of brief T-I7-02-2 (to be written in the new session).
- Later: approval of the expected markups of sets 1-6, 10 and 7-9.

## Next step
**Start development in a NEW lead session** (owner, 2026-12-10). Limits: at most 2 Opus workers at once; `make usage-check` before each start, > 50 % no new Opus, > 70 % finish only; start in steps; workers commit by step and ask early (`plans/briefs/_common-i7.md`, last section). Order on resume: T-I7-02-3 (Sonnet, uses ta-dev through the registry) can start at once; 03-1 (Opus, resume the stopped agent or a new one with the common part re-read), 04-1 finish (Opus), 05-3 finish (Sonnet); review the 9 readings of 03-2 and tell the owner which are real ambiguities.

PAUSED 2026-12-10 ~09:10 local: usage 90 % (5h window resets 13:00 CET). `make usage-wait-resume` in the background; on RESUME: `make usage-wait-stop` again, resume 04-1, 05-3, 03-1 (SendMessage keeps their context), review the readings of 03-2, wait for the owner's answers (CR-T-I7-00-1, CR-T-I7-02-1) before 02-2.

Before the pause: Wait for the wave-1 reports; review each, `make wait-sweep DIR=<worktree>`, verifier, PR per task.
