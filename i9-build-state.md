# Iteration 9 build state
Lead: Claude Sonnet 5.5   Branches: `integration/i9` (code, worktree `../ta-worktrees/i9-int`), `records/i9` (records, main
copy)   Updated: 2026-12-14

## Order
Plan: `plans/lead-i9.md`. Briefs: `plans/briefs/T-I9-*.md`, `_common-i9.md`. Logs `/tmp/ta-i9/<brief>/`. Worktrees
`../ta-worktrees/<brief>`. Decision logs `reports/i9/<brief>/`; incidents `reports/i9/incidents.md`; findings
`reports/i9-findings.md`; push log `reports/i9-pushes.md`.

## Status (milestone: stopped by the owner for a VM restart, 2026-12-14)
T-I9-01..05 merged into `integration/i9` 1905d83. CI cache warm-up 49373508688 success; AC-I9-18 passed on 1905d83
(`reports/T-I9-06-V.md`: 37, 21, 26, 37). AC-I9-19 done once by the owner, **not accepted yet**:
- works: pause and resume; stop and start of a run;
- remark 1 (finding 13): same text in all markers of one candle with different groups -> tech debt, separate iteration;
- remark 2 (finding 14): "скрываются маркеры стертых внешних ликвидностей";
- remark 3 (finding 15): "маркер смены тренда отобразился, а маркера исходной внутренней ликвидности нет".
Owner's decision: in **this** iteration check the code of the market structure module (`strategy-execution`) and
change it so that it forms, or does not delete, the needed markers. Display changes go to tech debt.
Stack `ta-dev` and the monitors are stopped; the load collector too. Volumes of `ta-dev` (candles, events of the live
runs, first run `dfed3224-358d-4d4c-b716-013433fb56ee`) are kept.

## Next step (new session, after the restart)
1. Start the load collector (`make load-collector-start LOAD_TAG=i9`), `load-wait-critical`, `usage-wait-stop`.
2. Remarks 2 and 3: read `docs/market-structure.md` (MS-43 .. MS-47, erased liquidity, internal liquidity and trend) and
   the module in `services/strategy-execution`; reproduce on the stored events. A conflict of the remark with the
   requirements is a change request / question to the owner before the change. Check for remark 3 whether D-044
   (M5/M3 markers only on their own chart) explains it. Then plan, brief (Sonnet worker), verifier, PR into
   `integration/i9`, dev acceptance of `strategy-execution` again, live check again.
3. Live stack: from `../ta-worktrees/i9-int`: `MARKET_DATA_MODE=replay REPLAY_CANDLES_PER_SECOND=5
   DEFAULT_STRATEGY_ID=market-structure DEFAULT_STRATEGY_TIMEFRAME=M1 KNOWN_STRATEGY_IDS=every-fifth-candle,demo-buy,demo-sell,demo-message,demo-h1-direction,market-structure
   make dev-up AGENT=lead-i9` (EURUSD is already imported; finding 12).
4. Then: transcripts `transcripts/i9` (AC-I9-20; logs of `/tmp/ta-i9` are copied to `transcripts/i9/logs`), reports,
   records to `main` after the owner accepts, cleanup. Plan `plans/lead-i9.md` step 7.

## Progress 2026-12-15 (new session)
- Collector (tag i9), load-wait-critical, usage-wait-stop started (logs in the session scratchpad).
- Remark 2 decided by the owner: keep ALL former `ext` markers (never `hide` an ext on a move). CR-T-I9-07-1 filed; finding 14a.
- Remark 3: on a synthetic break the code creates `int` at the old external's minute and hides the old `ext`; web keys by marker_id.
  Cause not found; owner chose reproduction on live data: `dev-up AGENT=lead-i9` started (log in scratchpad devup.log), then
  find the break events of the stored run, compare with the chart. Then plan T-I9-07, Sonnet brief, verifier, PR into integration/i9.
- T-I9-07-1 merged (PR 109, 403402e). Dev acceptance strategy-execution PASS (log /tmp/ta-i9/T-I9-07-A/acc.log). Live stack re-raised
  with the new code (http://127.0.0.1:15580/). Next: owner repeats the live check (remarks 2, 3); then transcripts, reports, records to main.

## Stopped 2026-12-15 (owner: another restart needed)
Stack ta-dev down (volumes kept), load collector and monitors stopped. Everything committed: T-I9-07-1 merged, acceptance passed.
Next step (new session): 1. start collector (`make load-collector-start LOAD_TAG=i9`), `load-wait-critical`, `usage-wait-stop`.
2. Live stack from `../ta-worktrees/i9-int` (same env as before, `make dev-up AGENT=lead-i9`; the code is already 403402e);
   owner repeats the live check (remarks 2, 3). 3. If accepted: transcripts/i9, reports, records to main, cleanup (plan step 7).

## Stopped 2026-12-15 (second restart)
T-I9-07-2 merged into integration/i9 (PR 110, 8bff3d2). Stack, collector, monitors stopped. NOT yet done on the new head: dev acceptance of strategy-execution.
Next step: 1. collector `make load-collector-start LOAD_TAG=i9`, `load-wait-critical`, `usage-wait-stop`. 2. `mkdir -p /tmp/ta-i9/T-I9-07-A`;
`make acceptance-dev SERVICE=strategy-execution` from ../ta-worktrees/i9-int (background, log there). 3. live stack (`make dev-up AGENT=lead-i9`, env as before);
owner repeats the live check. 4. then transcripts/i9, reports, records to main, cleanup (plan step 7).

## 2026-12-15 (after the second restart)
T-I9-08-1 merged (PR 111, 190e402): dev overlay publishes browser-facing ports on 0.0.0.0. Collector, monitors and ta-dev (code 190e402) are UP.
Open: dev acceptance of strategy-execution on 190e402 (not run yet); owner's live check (remarks 2, 3, rule of 14b); then transcripts, reports, records to main, cleanup.

## Stopped 2026-12-15 (third restart)
ta-dev, collector, monitors stopped. integration/i9 = 190e402 (T-I9-07-1, 07-2, 08-1 merged). Algorithm of the module and its check against the
stored run: `reports/i9-market-structure-algorithm.md` (scripts /tmp/ta-i9/algo, may be lost).
Next step: 1. collector (`make load-collector-start LOAD_TAG=i9`), `load-wait-critical`, `usage-wait-stop`. 2. `mkdir -p /tmp/ta-i9/T-I9-07-A`; dev acceptance
`make acceptance-dev SERVICE=strategy-execution` on 190e402 (not run yet), background. 3. `make dev-up AGENT=lead-i9` (env as before); the owner continues the live check
(levels, remarks 2, 3, rule 14b). 4. then transcripts/i9, reports, records to main, cleanup.

## 2026-12-15 evening (after the third restart)
Collector, monitors, ta-dev up on 190e402. Owner asked for a run from the very beginning of the replay: replay restarts at 2025-01-01 22:00 whenever market-data starts;
the run must be started while market-data is up (warm-up needs it; a run started with market-data stopped failed `process_exited`). Done by API (login with the dev app account,
pause replay, `POST /api/v1/runs`, resume): run 739ee6b1-6dca-40de-b768-07d7732a95d5, started at replay time ~22:13. Owner looks for markers in the wrong places and will report candle times.

## Stopped 2026-12-15 (owner: all off)
ta-dev, collector, monitors stopped; volumes kept (run 739ee6b1-... events in strategy_outcomes). integration/i9 = 190e402.
Owner's open question: candidate (MS-14) appears at any erasing of a level against the trend, no threshold; owner may want a rule change (decision, not a defect).
Open: dev acceptance of strategy-execution on 190e402 (not run), owner's live check; then transcripts/i9, reports, records to main, cleanup.
Start: collector, load-wait-critical, usage-wait-stop; dev-up (env as before); run start by API (pause replay, POST /api/v1/runs, resume) or from the page.

## 2026-12-16: experiment run with other ATR settings
ta-dev up on 190e402 with ATR period 7 and multiplier 2 on H1, M5, M3 (temporary overlay in the session scratchpad passed via
`DEV_OVERLAYS`, nothing in the repository changed; defaults stay 14 / 1.5). Run 0c169387-4c81-4e27-9918-f1e289499cdd from replay time 22:15. Owner looks at the levels.

## 2026-12-16: AC-I9-19 accepted by the owner
Owner: "принимаю, повторный просмотр вживую не требуется" (new ATR defaults 7 x 2 included, CR-T-I9-09-1).
Running: worker T-I9-09-1 (defaults). Next: verify, merge its PR on green CI, dev acceptance of strategy-execution on the
merged code, then transcripts, reports, push log (PR 109-111 missing), records to main, cleanup.

## 2026-12-16: closing
PR 112 merged (ac24050), dev acceptance of strategy-execution PASS 21/0. `ta-dev` stopped (`dev-leave`). Transcripts in
`transcripts/i9`. Reports: `reports/i9-summary.md`, `-resources.md`, `-findings.md`, `-pushes.md`.
Next: records into `integration/i9`, PR to `main`; merge only on the owner's word "вливай"; then cleanup (task
worktrees and local task branches, `i9-int`, `/tmp/ta-i9`; GitHub branches, volumes and images stay).
