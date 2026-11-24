# T-I3-08-fix2 Acceptance harness fixes: AC-I3-01, AC-I3-08, NC-I3-01
Status: DONE
Base commit: d63ce9c   Head commit: see the pull request

## What was done
All three failures are harness defects (class b); no service was changed and no assertion was loosened.

- AC-I3-01. Root cause: the simulated working project's volumes were created by the harness and written by a root helper
  (marker file). The non-root services cannot use such volumes: reproduced with the loki image as 10001:
  `mkdir /loki/rules: permission denied`, so loki never became healthy and `make up` exited 2 (work-up.log). PostgreSQL
  would fail next (`initdb: directory exists but is not empty ... dot-prefixed file`), and a bare volume never gets the
  databases the healthcheck expects. A real working project's volumes were written by its own services. Fix
  (`tests/acceptance/lib-i3.sh`, `work_create`): the working project is created by a real first `make up` on its own
  secrets, then `make down` (volumes kept), then the marker file is added to every volume; the later `make up` runs on the
  same secrets (they are never overwritten).
- NC-I3-01. Root cause: the check compares the end of `market.candles.v1` with a mark taken before the scenario. The scenario
  restored the stack (`configure MARKET_INSTRUMENT=`) before the check ran, which restarted market-data and started a full
  EURUSD replay (about 4 messages x 2447 rows = 9.6-9.8 thousand, the observed difference 9793 and 9637). The hint, the exit
  code 2 and the unready services were all correct. Fix: the restore moved from `nc01_scenario` to after
  `run_checks startup` in `run-fast.sh`; the mark is also taken only after `market-data` is stopped.
- AC-I3-08. Root cause: the last page state shows the M5 candle 2025-03-11T13:55Z, the last row of the fixture (13:59), so
  the replay (2447 rows at 100 per second, 25 s) had ended before the page, opened on a host with load 5-8, was read; the cursor
  could not advance. Not a web or gateway defect. Fix (`run-fast.sh`): AC-I3-08 runs at the slow rate (20 per second, about
  2 minutes); AC-I3-13 stays at the fast rate. The timeouts and assertions are unchanged.

## Verification
Project ta-test-fx, `ACCEPTANCE_SKIP_LINT=1 ACCEPTANCE_SKIP_CLEAN_TEST=1`, own volumes removed afterwards.
- Run 1, `make acceptance` (all steps): AC-I3-01 not failed (SKIP at its last part, `make clean-test` not run by design; the
  work-up, init exit codes and volume markers before it passed), AC-I3-08 PASS (143.5 s), AC-I3-02..07, 09..14, 16, 18 and
  NC-I3-02..08 PASS, NC-I3-01 FAIL (`assert 146048 == 136411`: the restore inside the scenario, found only after this run).
- Run 2, steps `up import startup` after moving the restore: NC_I3_01, NC_I3_03, NC_I3_04 `3 passed`. (The result table of
  that partial run is NOT RUN for the other checks, hence the make exit 2.)
- AC-I3-20 (lint) not run; it checks nothing this task touched except that `tests/acceptance/lint.sh` is not affected
  (shell only, `bash -n` passes).

## Deviations and substitutions
- `make clean-test` part of AC-I3-01 not run (it would remove other agents' `ta-test*` projects); AC-I3-20 (lint) not run
  in these runs; both unchanged by this task.
- AC-I3-08 now takes about 2 minutes longer in the fast set.

## Not done
nothing

## Change requests
none
