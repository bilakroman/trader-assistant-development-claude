# Iteration 7 build state
Lead: Claude Opus 5.5   Branches: `integration/i7` (code, worktree `../ta-worktrees/i7-int`), `records/i7` (records, main working copy)   Updated: 2026-12-10

## Order
Plan: `plans/lead-i7.md` (order table, traceability, decisions, checklist). Briefs: `plans/briefs/T-I7-*.md`,
`_common-i7.md`, `T-I7-03-vocabulary.md`. Logs: `/tmp/ta-i7/<brief>/`. Worktrees: `../ta-worktrees/<brief>`.
Wave 1 (together): T-I7-01-1, 01-2, 02-1, 03-1, 03-2, 04-1, 05-1, 05-2. Then: merge 01-1 (registry) before two agents
use the dev stack; 02-2 after 02-1 and CR-T-I7-00-1; owner approves sets 1-6, 10 -> 03-3; 04-2 after 03-2 + 04-1;
04-3 (sets 7-9, AC-I7-08); 05-3 after 05-1, 05-2; verifiers; T-I7-06.

## Background
Collector `LOAD_TAG=i7` (pid 1766); `make load-wait-critical`, `make usage-wait-stop` (lead session, logs in its scratchpad).

## Status
| Brief | Status | Branch / PR | Notes |
| --- | --- | --- | --- |
| T-I7-00 | DONE: tooling, prototype, catalogue rows (b08948b, CI 48493389347 green), AC-I7-16 exit 0, plan, briefs | records/i7, integration/i7 | finding 1 (self-test pin) -> CR-T-I7-00-1 to the owner |
| T-I7-01-2 | DONE: default tag `dev`; lint-tools 0, test-tools 83 passed (worker); lead ran AC-I7-04 real check in `/tmp/ta-i7/T-I7-01-2/mon` (dev, i7 file names), main collector untouched; sweep clean (only own pipe) | task/T-I7-01-2 764866b local | goes into PR `task/T-I7-01` with 01-1; verifier T-I7-01-V after 01-1 |
| T-I7-05-1 | DONE: strategy_events matched by instrument (deliveryKey), a connection once; lint 0, test 272 passed, boundaries 0 (worker); lead reviewed the diff (7 files, domain only); sweep 0 | task/T-I7-05-1 8416dfb local | PR `task/T-I7-05` with 05-2; set checks 05-3 |
| T-I7-05-2 | DONE: MarkerActions, label `<text> (<TF>)`, selectors `marker-texts`, `marker-timeframes`; lint/test (304)/boundaries 0 (worker); lead: existing acceptance reads only the count of `marker-labels`; sweep 0 | task/T-I7-05-2 b4323d2 local | merged with 05-1 into task/T-I7-05 792e012 (worktree ../ta-worktrees/T-I7-05) |
| T-I7-05-3 | RUNNING (sonnet) | task/T-I7-05-3 from task/T-I7-05 | set checks AC-I7-12, 13, NC-I7-01; dev runs gateway, web |
| T-I7-01-1 | DONE: registry (`devstack/registry.py`, `make dev-leave`, AGENT/AGENT_PID), lint-tools 0, test-tools stack 112 (worker), real check in ta-dev passed (worker); deviations: a held dependency is refused too, dev-down refused while others hold (accepted: protects the bind mounts of the holder); lead swept a leftover probe waiter (KILL=1, finding 3) | task/T-I7-01-1 5c6cb34 local | merged with 01-2 into task/T-I7-01 9bc4341 (worktree ../ta-worktrees/T-I7-01); verifier T-I7-01-V running |
| T-I7-01-V | PASS (lint-tools 0, test-tools stack 112 + load-monitor 77, real check ta-dev, sweep 0); PR #88 CI 48496098325 green, MERGED as d76361b; push CI 48496426479 running | task/T-I7-01 c1578c8 | merge after green |
| T-I7-02-1 | DONE without code fix: the line is written; lost only by `docker logs` under gelf without a UDP listener (dev stack without observability) -> CR-T-I7-02-1 to the owner; test `integration/start_line_test.go`; lint/test/boundaries 0; sweep 0 | task/T-I7-02-1 b1db58d local | finding 4 (pre-existing integration failure) |
| T-I7-01-1 .. 05-2 (wave 1) | RUNNING, started 2026-12-10 ~08:16 local (01-1, 01-2, 02-1, 05-1, 05-2 sonnet; 03-1, 03-2, 04-1 opus) | task/<brief> | |

## Open questions to the owner
- CR-T-I7-02-1: TD-10 cause is the gelf driver of the dev stack without a listener; recommended: accept TD-10 by the test and AC-I7-01, record the dev-stack logging as debt.
- CR-T-I7-00-1: the pin 1.3.0 -> 1.4.0 of `selftest/test_contracts.py` in the write set of T-I7-02-2.
- Later: approval of the expected markups of sets 1-6, 10 and 7-9.

## Next step
Wait for the wave-1 reports; review each, `make wait-sweep DIR=<worktree>`, verifier, PR per task.
