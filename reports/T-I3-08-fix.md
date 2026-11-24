# T-I3-08-fix Fixes of the defects found by the iteration 3 acceptance suite
Status: PARTIAL (defects 1, 3, 4 fixed; defect 2 not reproduced, no web change)
Base commit: 247ecf5   Head commit: see the pull request head

## What was done
1. Gateway: `CANDLE_SOURCES` in `StreamMessageParsers.ts` is now `synthetic`, `provider`, `histdata`, exactly the enum of `source` in `common.schema.json`; unit tests accept each value and reject an unknown one.
2. Web: no change (see Not done).
3. `make up` (NC-I3-01): when `docker compose up -d` fails, `deploy/wait-ready.sh` still runs (timeout `FAILED_UP_WAIT_S`, default 5 s), prints the import hint and `make up` exits 1 with "docker compose up -d failed". Root cause in the script too: `compose ps` shows exit code 0 for a restarting container (`restart: unless-stopped`), so the hint check never fired; it now reads `docker inspect` (`exited` or `restarting` with exit code 2).
4. Makefile: CR-T-I3-07-1 option 1 (`acceptance-regression-run` calls `tests/acceptance/run.sh regression`, added to `.PHONY`, comment fixed).

## Verification
- `make test-gateway`: 25 suites, 245 tests pass. `make test-web`: 23 files, 264 tests pass.
- `make lint-gateway lint-web` (stack stopped): pass. `make compose-check`: ok.
- End to end in project `ta-test-08f` (replay, fixtures of tests/integration and the 2447-row EURUSD fixture of T-I3-07, ports +30000, removed with `down -v` afterwards):
  - NC-I3-01 (nothing imported): `make up` printed "market-data exited with code 2: ... run 'make import-histdata HISTDATA_DIR=...'" and exit status 2 from make (Error 1 of the recipe). Before the script fix the output had only "not ready after 5s".
  - Rewind (AC-I3-09 flow, headless Chromium of the acceptance image): idle page; page with an active run at 4 candles/s; page with an active run at 20 candles/s restarted at 2025-03-10T10:11Z. In all three the page reset to the first candle (count 2-12) within 1 s, kept pace with the replay, the run showed `failed` after 2-23 s, no navigation. Gateway with the `histdata` fix, web unchanged.

## Deviations and substitutions
- The rewind end-to-end check used my own probe script (not the acceptance test), because the acceptance suite is on the T-I3-07 branch.

## Not done
- Defect 2 (web does not follow a rewind): not reproduced, so no change. The web already implements ws-protocol.md "Rewind" (CandleSeries.isRewoundBy, MarketFeed.restartAfterRewind, unit tests in MarketFeed.test.ts, CandleSeries.test.ts, ChartState.test.ts, BufferedStream.test.ts). Reading of the T-I3-07 evidence: the failed page state (count 1683 contiguous from the first fixture row, last 2025-03-11T01:15Z) is what a page that followed the rewind shows about 84 s after the restart at 20 candles/s. The failing assertion `s.last_open_time < last_before` is true only while the replay has not yet caught up with the pre-restart position; the preceding waits (run `failed` is shown 2-23 s after the restart in my runs, longer on a loaded host) plus the host load can consume that window. The lead should re-run AC-I3-09 on the fixed gateway; if it still fails, send the failing state with the timeline (restart time, time of `run-state failed`) and I will look again.

## Change requests
none new (CR-T-I3-07-1 applied)
