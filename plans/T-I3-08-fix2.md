# Plan T-I3-08-fix2
Agent: worker (Sonnet 5.5)   Started: 2026-11-24   Branch: task/T-I3-08-fix2 from origin/integration/i3 (d63ce9c)

## Context collected
- Evidence of the fast run in tests/acceptance/.run (facts, logs/pytest-*.log) and /tmp/ta-lead/acceptance-fast2.log.
- AC-I3-01: work-up.log: `loki` unhealthy in the simulated working project. Reproduced: loki as 10001 on a volume holding a root-owned marker gets `mkdir /loki/rules: permission denied`. Also PostgreSQL's initdb refuses a data directory holding a (dot) file ("exists but is not empty"), and an empty postgres volume never gets the init script databases the healthcheck needs. Class: (b) harness. A real working project's volumes were written by its own services.
- NC-I3-01: pytest-startup.log: `candles were published: assert 134872 == 125079`; 9793 = about 4 messages x 2447 fixture rows = one full EURUSD replay. The topic mark is taken while market-data (restarted by the previous `configure`) is still replaying. Class: (b) harness (mark taken before market-data is stopped). The hint, exit code 2 and unready services were all fine.
- AC-I3-08: pytest-pages.log: last page state candle 2025-03-11T13:55Z (M5) = last fixture row 13:59. The replay (2447 rows at 100/s = 25 s) had already ended when the page was open and read, on a host with load 5-8. Class: (b) harness (precondition "page open before the replay ends" depends on speed).

## Steps
- [x] 1. lib-i3.sh: work_create populates the working volumes with a real first `make up` + `down`, then writes the marker files
- [x] 2. lib-i3.sh: nc01_scenario stops market-data before taking the topic mark
- [x] 3. run-fast.sh: AC-I3-08 runs at the slow rate, AC-I3-13 at the fast rate
- [x] 4. acceptance lint (lint.sh) and re-run of the three checks (ACCEPTANCE_STEPS) in project ta-test-fx
- [x] 5. Report, PR into integration/i3

## Deviations
- Step 2: the first fix (stop market-data before the mark) was not enough: the scenario restored the stack before the check read the topic. The restore moved after `run_checks startup` in run-fast.sh.
- Step 4: the full fast set minus lint and clean-test ran once, then steps `up import startup` for NC-I3-01.
