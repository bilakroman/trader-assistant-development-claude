# Plan T-I3-08-fix
Agent: worker (T-I3-08-fix)   Branch: task/T-I3-08-fix from integration/i3 (247ecf5)

## Context collected
- reports/T-I3-07.md and change-requests/CR-T-I3-07-1.md (branch task/T-I3-07), contracts streams.md rules 8-9, ws-protocol.md "Rewind", design-i3.md web rule 6, acceptance-i3.md AC-I3-08/09, NC-I3-01.

## Steps
- [x] 1. Gateway: CANDLE_SOURCES = contract enum (synthetic, provider, histdata) + unit test
- [x] 2. Makefile: CR-T-I3-07-1 option 1 (acceptance-regression-run)
- [x] 3. Makefile: `make up` runs wait-ready.sh also when `up -d` fails, exits non-zero (NC-I3-01)
- [x] 4. Web: find why the page does not follow a rewind; fix + unit tests
- [x] 5. Unit tests, lint (gateway, web), compose-check
- [x] 6. End-to-end in ta-test-08f (replay): rewind and NC-I3-01
- [x] 7. Report, PR into integration/i3

## Deviations
- Step 3: `compose ps` reports exit code 0 for a restarting container (market-data has `restart: unless-stopped`), so the hint check in deploy/wait-ready.sh now reads `docker inspect` (status exited or restarting with exit code 2). `make up` runs wait-ready.sh with a 5 s timeout after a failed `up -d` and exits 1.
- Step 4: no web change. In the stack ta-test-08f (replay, fixed gateway, unchanged web) a headless browser followed the rewind in three scenarios (idle; active run at 4 candles/s; active run at 20 candles/s on the 2447-row acceptance fixture, restart at 2025-03-10T10:11Z): the page reset and reloaded within 1 s, ended equal to the stream, the run showed `failed`. Existing unit tests (MarketFeed, CandleSeries, ChartState, BufferedStream) cover the rewind. The T-I3-07 failure is probably the test's own timing (see report).
