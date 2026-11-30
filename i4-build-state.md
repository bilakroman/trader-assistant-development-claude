# Iteration 4 build: state

Lead state file (D-053). Newest entry first. Package 1.3.0, docs commit 88443fb.

## Log

- 2026-11-30 Docs issue #5 deleted on the owner's instruction: as in iterations 2 and 3, the documentation session
  collects the results itself from `main` (reports/i4-summary.md, i4-resources.md, change-requests/CR-T-I4-*.md,
  "Open items" below); the owner instructs it. Also done: 3 remaining duplicate images deleted by the owner; 16
  worktrees and 24 local branches removed, 1012 orphaned anonymous volumes pruned (free disk 13 GB); integration/i2's
  last commit carried into main (PR 67) and the branch deleted. Remote branches kept (owner).

- 2026-11-30 ITERATION 4 CLOSED on the development side. Request to the documentation repository filed:
  bilakroman/trader-assistant-development-docs-claude issue #5 (status for plan.md and i4/results.md, CR register
  CR-T-I4-01-1 .. 10-4, owner decisions, wording changes, open items). Recording itself is done by the documentation
  session. Last 3 duplicate images (ta-work-sim-gateway, ta-work-sim-strategy-execution, ta-i3-07/gateway:patched):
  owner said delete; the lead's `docker rmi` was refused by the permission classifier -> owner runs it by hand.
  usage-wait-stop no longer needed. Scratch worktree ta-worktrees/i4-16-scratch kept (owner did not ask to delete).

- 2026-11-30 integration/i4 MERGED INTO main (PR 65, CI green). Remaining: the documentation repository records
  (plan.md status, docs/03-iterations/i4/results.md, CR register, owner decisions; list in "Open items" below), then
  a last records commit (state, plans/lead-i4.md step 9) into main. Docs session not running: owner to start it.

- 2026-11-30 OWNER: AC-I4-16 accepted ((a)..(c)); full T-I4-10 sequence not needed; old duplicate images of
  iterations 1..3 deleted by the lead on instruction (16 tags; 3 missed ones left for the owner: ta-work-sim-gateway,
  ta-work-sim-strategy-execution, ta-i3-07/gateway:patched). PR 64 (acceptance in reports) merged. Next: PR
  integration/i4 -> main, then the documentation repository records (docs session not running).

- 2026-11-30 T-I4-09b merged (PR 62, CI 46396010329 green, 0 Node.js 20 warnings); web set 23/23, selftest 0.
  T-I4-10 reports merged (PR 63, CI 46396931080 green, 440940f): i4-summary, i4-resources, T-I4-10 plan/report,
  CR-T-I4-10-4 (selection: contracts/*.md selects no set). AC-I4-16 prepared: local scratch branches
  scratch/i4-16-service (-> strategy-outcomes) and scratch/i4-16-contracts (-> every set) in ta-worktrees/i4-16-scratch.
  WAITING FOR THE OWNER: AC-I4-16; then merge integration/i4 into main and the documentation repository records.

- 2026-11-30 OWNER DECISIONS: AC-I4-12 -> the lead fixes the test (T-I4-09b, CR-T-I4-10-2, branch task/T-I4-09b,
  259bcbe; selftest + web set running, logs acceptance-logs/T-I4-09b/). AC-I3-09 -> recorded as a defect and handed to
  later iterations (CR-T-I4-10-3), no diagnosis in iteration 4.

- 2026-11-30 T-I4-10 acceptance-all on 52d8657 (log acceptance-logs/T-I4-10/acceptance-all.log, exit 2): market-data
  PASS 9:07, strategy-execution PASS 8:36, strategy-management PASS 8:46, strategy-outcomes PASS 1:29, gateway PASS 5:55,
  web FAIL 13:15 (22/23), system FAIL 37:35 (31/32).
  1. AC-I4-12 (web, new check of T-I4-09; first run on the full code): TEST DEFECT. The reload part passes (M3
     remembered); the last part opens `new_chart_page()`, which is a fresh browser context (empty localStorage), and
     waits for "the remembered M3"; the page correctly shows the default M1 (design.md: remembered in local storage).
     Fix belongs to tests/acceptance (T-I4-09 follow-up): select M3 after opening instead of expecting it remembered.
  2. AC-I3-09 (system): fails again (81 s), 1 of 3 complete runs on the merged code. Last page state: run
     failed/data_rewound, last_open_time 2025-03-10T19:55 while replay cursor 19:05 -> the page never reloaded
     (missed rewind, not the reload race). web: rewind = live candle with open_time < latest drawn AND sequence >
     highest drawn (CandleSeries.isRewoundBy) -> MarketFeed.restartAfterRewind; gateway has no sequence filter. Cause
     not found; needs browser console + gateway WS logs of a failing run. Questions to the owner (7d usage 90 %).

- 2026-11-30 09:00 T-I4-10: make audit exit 0 (composer audit: no advisories), make lint exit 0 (logs
  acceptance-logs/T-I4-10/audit.log, lint.log). Warm-up of 52d8657 green. acceptance-all started on 52d8657 in
  ta-worktrees/gate-i4 (detached), log acceptance-logs/T-I4-10/acceptance-all.log; image list before it in
  images-before-acceptance-all.txt (69). No answer from the owner on the shortened sequence yet: acceptance-all is
  needed in either case; the separate system set and acceptance BASE=origin/main are not run unless the owner asks.

- 2026-11-30 T-I4-06 ACCEPTED, PR 61 merged (52d8657, CI 46376683407 green). Lead run 3 (fix/system3.log): system
  PASS 32/32, AC-I3-09 PASS 141 s (restart 07:34:00 UTC, page reload 07:34:21..23); test-market-data 0, lint 0.
  AC-I3-09 not reproduced on the merged branch (2 complete runs); root cause of the 6 earlier failures not proven
  (hypothesis: timing race); watched in T-I4-10. Deviation: no separate verifying agent (lead ran the checks itself, 7d
  usage 90 %).
  T-I4-10 started (lead): audit + lint under the lock (logs acceptance-logs/T-I4-10/). Proposed to the owner: skip the
  separate system set (just passed on identical code) and `make acceptance BASE=origin/main` (selects every set = same
  as acceptance-all); one acceptance-all from a clean state.

- 2026-11-30 08:20 RESUMED (usage 5h 1 %, 7d 90 %; load 0.7; 11 GB free; no ta-test object). usage-wait-stop running.
  Because of the 7d figure the lead finishes T-I4-06 itself instead of a fresh worker: one locked job in
  ta-worktrees/T-I4-06 (fix/sys3.sh: system set with fix/follow.sh, then test and lint of market-data; logs
  acceptance-logs/T-I4-06/fix/system3.log, follow-*.log, test.log, lint.log, sys3.status). This is the 2nd of the 3
  allowed system runs (run 2 stopped by the pause, its follow logs moved to fix/run2-stopped/).

- 2026-11-29 PAUSE COMPLETE: T-I4-06 worker 2 handed back at 344729a (merged integration/i4). System run 1 PASS 32/32
  (40:07; AC-I3-09 PASS, AC-I4-13 PASS; one-offs did not recur); market-data set 28/28 (M3 checks pass). AC-I3-09
  root cause NOT proven (no reproduction on the merged head); hypothesis: timing race after restart. Next on resume:
  one system run with fix/follow.sh capture, then test/lint of market-data on the final head, report, ci-wait PR 61.
  No ta-test container, lock free.

- 2026-11-29 PAUSED by the owner. T-I4-06 worker 2 told to stop its run, remove its ta-test* project, commit wip, tick
  the plan with AC-I3-09 findings and hand back; usage-wait-stop stopped. RESUME: usage-check; `docker ps -a --filter
  name=ta-test` (remove only a leftover of T-I4-06 via run-set.sh --remove); read plans/T-I4-06.md; fresh worker for
  AC-I3-09 from the plan (max 3 system runs); then merge PR 61, T-I4-10 integration (acceptance-all incl. T-I4-09 pass
  part), reports, owner AC-I4-16. At the end: documentation repository open items (section above).

- 2026-11-29 22:15 T-I4-06 worker 1 PARTIAL (PR 61, 46cf0a4, CI 46309974541 green; context 201k). test/lint/compose-check
  0. Sets: market-data 21/22 (AC-I3-07 KeyError M3 in TIMEFRAME_RANK: CR-T-I4-06-1, already fixed by T-I4-09); system
  FAILS AC-I3-09 in all 6 runs (after the market-data restart the page keeps old candles, no full load; passed at the
  gate on the base); one-offs AC-I2-14 canary, AC-I2-05, AC-I3-08; one run lost to a DNS timeout to auth.docker.io.
  The worker ran the system set six times (heavy). Fresh worker 2 (Sonnet): merge integration/i4, diagnose AC-I3-09
  with logs captured during the run, fix in market-data, at most 3 system runs. Usage 5h 20 %, 7d 88 %.

- 2026-11-29 T-I4-09 ACCEPTED (first part), PR 60 merged (9c142c0, CI 46305511752 green). Management part of AC-I4-11
  aligned with the owner decision: DEFAULT_STRATEGY_TIMEFRAME=M3 accepted (fails on 88adb7d for the M3 reason), M2
  refused with a line naming the variable (passes). selftest 0 (42). Paths inside tests/acceptance, plans, reports, CR.
  Second part (every new check passes after T-I4-06..08) at integration. Waiting for T-I4-06.

- 2026-11-29 OWNER DECISION on CR-T-I4-09-1: strategy-management does NOT check the strategy's main timeframe at its
  start (not its responsibility); the design-i3 sentence meant the check at run start, which strategy-execution does
  (start_rejected). No service change. The management part of AC-I4-11 is aligned with this in T-I4-09 (M3 accepted
  as a valid DEFAULT_STRATEGY_TIMEFRAME, an unknown value refused). FOR THE DOCUMENTATION REPOSITORY AT THE END OF THE
  ITERATION: record CR-T-I4-09-1 and this decision; reword design-i3.md line 95 and the strategy-management part of
  AC-I4-11 in acceptance-i4.md accordingly.

- 2026-11-29 T-I4-07 ACCEPTED, PR 59 merged. Lead re-run (lock wait loop, no model polling): lint 0 and test 0 in the
  four services, counts as reported (265 / 276 / 296 / 195). Paths inside the allowed set (verifier).

- 2026-11-29 T-I4-09 worker 2 PARTIAL (PR 60, d11adde, CI 46288276544 green). Against 88adb7d: selftest 0 (42); every
  earlier check PASS in six sets; new checks FAIL for the M3 reason in market-data (6), gateway (3), strategy-outcomes
  (AC-I4-11), web (AC-I4-12). strategy-execution AC-I4-11 PASSES before T-I4-06..08: expected, T-I4-07a (M3 in
  Timeframe) is already in the base; the check asserts start_rejected for the main-timeframe mismatch. CR-T-I4-09-1:
  strategy-management never compares DEFAULT_STRATEGY_TIMEFRAME with the strategy's main timeframe (design-i3 line 95
  requires it, AC-I4-11 checks it; no document says where management learns the main timeframe). Reference case M15
  fails. Lead: documentation gap, question to the owner (options: config id:timeframe / drop the rule / known failure).
  T-I4-07 lead re-verification waiting for the lock (first verifier timed out on the lock after 60 min, nothing ran).

- 2026-11-29 T-I4-07 worker DONE (PR 59, a620b70, CI 46281234389 green): lint/test 0 in four services (gateway 265,
  strategy-execution 276, strategy-management 296, strategy-outcomes 195); make acceptance 54 PASS (four sets, 30:46).
  Lead review: one Timeframe type per service + unit test comparing it with the contract enum (runtime images hold no
  contracts; accepted as "uses the contract enum"); strategy-management gains M3 and H1 (design-i4: contract enum incl.
  DEFAULT_STRATEGY_TIMEFRAME); strategy-outcomes no longer rejects H1 (iteration 3 defect fixed). Verifier (Haiku)
  re-running lint/test of the four services.

- 2026-11-29 T-I4-09 worker 1 handed back (context 349k): PARTIAL at 52e581a, all checks written; selftest 0; market-data
  22 earlier PASS / 6 new FAIL (M3 reason); gateway 19 PASS / 3 AC-I4-10 FAIL (M3 reason); run-all stopped after gateway.
  Fresh worker 2 (Sonnet) started: strategy-execution, strategy-management, strategy-outcomes, web on the 88adb7d
  services, report, PR. Usage 10 % (new window), 7d 81 %.

- 2026-11-29 T-I4-08 ACCEPTED, PR 58 merged (eca4975, CI 46267729301 green). Worker (Haiku): test-web 278 passed, lint 0,
  web set 23/23 (12:39). Lead review: Timeframe.M3 + all() order, MarkerLayout unchanged (places by candle open),
  tests for M5 10:05 on M3 10:03 and H1. Lead re-run: lint-web 0, test-web 278 passed. AC-I4-12 not yet in the set
  (T-I4-09): web set runs again at integration. Deviation: no separate verifying agent (small change, lead re-ran).
  T-I4-09 worker over 200k tokens (339k): told to hand back after its current run.

- 2026-11-29 14:20 GATE "Split accepted" PASSED on 36df5db: the six service sets PASS in acceptance-all (above); system
  re-run PASS 31/31, 35 min 7 s (end load 4.05; system peaks accepted by the owner); acceptance-selftest 0 (38, catalog
  complete). Durations: market-data 9:50, strategy-execution 13:14, strategy-management 8:21, strategy-outcomes 2:11,
  gateway 9:31, web 14:21 (targets 10 min: strategy-execution and web over, record in i4-resources), system 35:07
  (target 30, over). Gate deviation: system re-run alone after the environment cause (local branch) was removed,
  not a second full acceptance-all. Next: T-I4-06 (Sonnet), T-I4-07 (Sonnet: four services, PHP/Go/Python), T-I4-08
  (Haiku: simple, web only), T-I4-09 (Sonnet, agent that wrote no services) started together; heavy jobs through the
  lock. WORKER-RULES-i4.md: make ci-wait, AGENTS.md context-economy items, usage note updated.

- 2026-11-29 13:35 GATE acceptance-all on 36df5db: 93 min 35 s. market-data PASS 9:50, strategy-execution PASS 13:14,
  strategy-management PASS 8:21, strategy-outcomes PASS 2:11, gateway PASS 9:31, web PASS 14:21, system FAIL 35:45
  (30/31: AC-I2-14 secrets-history, 1 leak: generic-api-key plans/T-I4-05.md:368 in 636c393, the known false positive,
  reachable only from the local branch task/T-I4-05-fix; the scan clones the local repository with all its branches).
  Not in integration/i4. Lead: removed the local worktree and branch task/T-I4-05-fix (clean, b39b2d9 on origin);
  remote branch deleted on the owner's instruction (13:45). System set re-run (log acceptance-logs/gate-i4/system-rerun.log).

- 2026-11-29 12:xx Owner: usage-limit monitoring fixed (3ef5652, CR-LEAD-I4-4: usage-wait-stop waits on through stale
  data) and fully usable again; the D-072 fallback (heavy jobs one at a time because of no fresh data) is lifted.
  `make usage-wait-stop` restarted with the new code (usage 16 %). Gate acceptance-all still running.

- 2026-11-29 12:00 PR 50 merged (254a4ee, CI 46251126126 green; warm-up 46251720867 green). T-I4-05b DONE: lint-web 0,
  test-web 268 passed, web set 23/23 three runs (776 s each, peak load 1.92), PR 57 CI 46254434066 green, merged
  (36df5db). CR-T-I4-05-1 resolved. GATE "Split accepted" started: `make acceptance-all` on 36df5db in
  ta-worktrees/gate-i4 (detached), log ta-worktrees/acceptance-logs/gate-i4/acceptance-all.log, under the lock.

- 2026-11-29 11:20 RESUMED (usage 5 %, load 0.2, 12 GB free, no ta-test object). `make usage-wait-stop` running in the
  background (log ta-worktrees/acceptance-logs/lead/usage-wait-stop.log). PR 50 had no CI for 212ebd9: CONFLICTING with
  integration/i4 (Makefile: tool targets of PR 52-56 vs removed old runners). Lead merged integration/i4 into
  task/T-I4-05 (a0b2624: tool targets kept, acceptance-i3/regression/run stay removed); `make ci-wait PR=50` running.
  T-I4-05b (CR-T-I4-05-1 option 1) done by the lead on task/T-I4-05b (ce4a7f6, from a0b2624): web refreshes the
  freshness reading every min(1 s, update interval / 2). Running under the lock: lint-web, test-web, web set x3
  (logs ta-worktrees/acceptance-logs/T-I4-05b/). NEXT: merge PR 50 on green CI; PR for T-I4-05b; gate acceptance-all.

- 2026-11-29 10:xx Still PAUSED for task work. Owner's request: CR-LEAD-I4-3 (fewer wake-ups of agents) filed in the
  documentation repository (docs PR 3), accepted as D-073 (merge 5871190); AGENTS.md copied by PR 56 (CI green,
  merged e2ba9bc): "Context economy and visibility" items 8-14, briefs now repeat rules 1-5 and 8-13. Open: the
  CR-T-I4-* requests (01-1, 04-1, 10-1 on integration/i4; 05-1, 05-2 only on task/T-I4-05) are not in the docs
  register; CR-T-I4-05-2 (accepted) still needs NC-I2-07 in docs/acceptance.md. NEXT on resume unchanged.

- 2026-11-28 23:xx PAUSED by the owner. Fix cycle 2 report: PARTIAL, b39b2d9 on task/T-I4-05-fix. Runs: market-data
  22/22 (10:17, load 3.52), strategy-execution 16/16 (13:35, load 4.74), strategy-management 13/13 (8:35, 2.30), web
  23/23 on run 3 (12:34, 1.73), system 30/31 (34:08, 8.51; AC-I2-14 failed on a gitleaks false positive in a plan line
  of 636c393). Lead: squash-merged the fix branch into task/T-I4-05 (d79e82b) so 636c393 stays out of history; CR
  CR-T-I4-05-2 (NC-I2-07 10 s reconnection margin, owner accepted) at 212ebd9. CI of PR 50 for d79e82b/212ebd9 not
  yet confirmed (make ci-wait missing on the task branch's Makefile: run it from integration/i4). Owner on
  CR-T-I4-05-1 (web freshness timer, AC-I2-21 b flaky): option 1, a web fix task AFTER the pause. NEXT on resume:
  usage-check; CI of PR 50; web fix task T-I4-05b (CR-T-I4-05-1 option 1) with the web set; then the gate
  acceptance-all; remind the owner of the refreshInterval problem at the end of T-I4-05.

- 2026-11-28 22:20 usage-wait-stop ended with "no fresh data" (usage file 195 s old): the status line's
  refreshInterval (60 s) does not fire while sessions wait; the file updates only after answers. Owner: until it is
  fixed follow D-072 (heavy jobs one at a time, usage-check before each worker). REMIND THE OWNER of this problem at
  the end of T-I4-05 and in i4-summary. Owner: no messages without substance (lead and subagents; added to
  WORKER-RULES-i4.md and T-I4-05-BRIEF.md).

- 2026-11-28 17:45 RESUMED after the usage limit (owner added tools/usage-limit, make ci-wait, make agent-status,
  AGENTS.md D-071/D-072; CR-LEAD-I4-1, CR-LEAD-I4-2). usage-check 39 %; `make usage-wait-stop` running in the
  background. Fix cycle state: 636c393 (F.1-F.9 done, selftest 38), uncommitted strategy-execution batching; runs:
  strategy-execution PASS, strategy-management FAIL 12/13 (new NC-I2-07 test at the 60 s boundary: broker restart
  took ~60 s, run reached running at 61 s, test expected start_timeout; test defect). Fresh worker (fix cycle 2)
  started: fix NC-I2-07 timing, run market-data, strategy-execution, strategy-management, web, system. Logs:
  ta-worktrees/acceptance-logs/T-I4-05-fix2/<set>.log.

- 2026-11-28 15:30 GATE REVIEW (read-only agent, catalog vs documents vs old tests): acceptance.md 41 ids: 32 OK, 5
  stricter, 4 not OK; acceptance-i3.md 28 ids: 23 OK, 2 stricter, 3 not OK. WEAKER THAN THE OLD TEST: AC-I3-11 (four
  of five demo strategies no longer on the real stream), AC-I2-03 (login_failed audit line not queried in Loki).
  WEAKER THAN THE DOCUMENT (as in i3): AC-I3-02 (import memory), NC-I2-07 (broker downtime not measured; accepts
  start_timeout), NC-I1-05 (other containers healthy), AC-I3-08 (fresh 10 s window), AC-I2-15 (measure assertions
  now a gate step). Catalog: AC-I1-01 wording, NC-I1-05 cite design.md 252-253, ids AC-I1-08/09/10/12, NC-I1-03
  missing (retired by AC-I2-17). Verdicts: web replay config OK (system runs the real replay config), AC-I3-08 two
  pages OK in system, overflow log not a pass condition, step 6 deviations OK except AC-I3-11. Lead decision: fix all
  before the gate (AC-I4-07: earlier pass conditions). Fix worker on task/T-I4-05-fix (own worktree) while
  acceptance-all runs on the T-I4-05 worktree; then merge into task/T-I4-05 and repeat acceptance-all.
- 2026-11-28 15:35 Owner: the running acceptance-all was stopped (SIGINT after 8 min 17 s, in market-data; its
  result would not count for the gate). Project removed by the runner trap, no ta-test object left, lock free.

- 2026-11-28 15:00 T-I4-05 step 6 system DONE, PR 50 (dbd8f35, CI 46148241651 green 7m7s): system set 30/30 first run,
  29 min 49 s, PEAK LOAD 10.02 (75/179 samples > 3), memory 1599 MiB; selftest 0 (34, catalog complete, marker refused),
  acceptance lint 0, make lint 0; old runners and checks/ removed. OWNER DECISION: accept the load peaks of the system
  set (runs only at integration and the gate); record them in i4-resources as a known exception; service sets keep
  the load < 3 rule. Step 6 deviations for the gate review: AC-I1-11 empty database by DELETE FROM candles instead of
  make clean && make up; AC-I1-01 judged with AC-I2-01's 300 s; AC-I3-11 system part one strategy (five in the service
  sets); clean-test only when no foreign ta-test* project exists; AC-I4-02 "one service set" part only in
  acceptance-all. NEXT: gate "Split accepted": make acceptance-all on the T-I4-05 head (shared runner code changed in
  step 6) + catalog review against the documents.

- 2026-11-28 13:30 T-I4-05 step 5 web DONE (fb9202a): 23/23 (19 + common), 11 min 12 s (target 10, recorded), peak load
  1.37, memory 663 MiB, first run green; gateway stub extended (feed, scenarios, test controls; contract-validated).
  GATE REVIEW NOTES: (a) replay-mode page checks run with the generator configuration of web (freshness floor 0, i3
  used 5 s) - check against the documents that no condition depends on the replay floor; (b) AC-I3-08 page part opens
  its two pages one after the other instead of together (whole check also in the system set). Step 6 system started.

- 2026-11-28 12:50 RESUMED after the host reboot: gh logged in, no ta-test container, 13 GB free, load 0.3. Step 5 had
  only context (1a6b51f); fresh step 5 web worker started.

- 2026-11-28 PAUSE for a host reboot (owner). Step 5 web worker told to stop, remove ta-test-web, commit wip, push.
  RESUME: check `gh auth status` (keyring after reboot, see memory), `docker ps -a --filter name=ta-test` (remove only
  a leftover ta-test-web with `tests/acceptance/run-set.sh --remove web` in ta-worktrees/T-I4-05), `df -h /`; read the
  step 5 section of plans/T-I4-05.md; start a fresh step 5 worker from it (brief ta-worktrees/T-I4-05-BRIEF.md), then
  step 6 system (AC-I4-15 per CR-T-I4-10-1 in the catalog), then the gate "Split accepted" with the gate review notes
  above (AC-I3-02 memory, NC-I1-05 merge, gateway overflow log).

- 2026-11-27 23:35 T-I4-05 step 4 gateway DONE (0c85685): 19/19 (15 + common), 6 min 11 s, peak load 2.74 (one sample
  3.05), memory 623 MiB, first run green; NC-I2-01 stricter, gateway part of NC-I2-02/03 added, AC-I2-02 stricter (no
  request reaches a stub). KNOWN LIMITATION for i4-summary: ws-protocol.md says the gateway logs a buffer overflow; it
  logs only "connection closed"; no acceptance check asserts it (no CR filed by the worker; lead to decide at T-I4-10).
  Lock incident: a background sampler held the lock; brief amended. Step 5 web started.

- 2026-11-27 22:20 T-I4-05 step 3 strategy-management DONE (f9ee1cf): 10/10 (6 + common), 4 min 29 s, peak load 2.27,
  memory 537 MiB, first run green; review found nothing weaker (NC-I2-02, NC-I3-04 stricter). GATE REVIEW NOTE:
  NC-I2-02/03 now call strategy-management directly (design table); the gateway's relay of those answers must be
  covered by the gateway set (told to step 4). Step 4 gateway started.

- 2026-11-27 21:41 RESUMED after the usage-limit reset. Step 3 paused cleanly at 66fc78c (code, selftest, lint done;
  set run left); no ta-test container left. Fresh worker for the step 3 run-and-fix cycle started. Disk 13 GB.

- 2026-11-27 23:00 PAUSE (D-042): usage limit reached. Step 3 (strategy-management) worker told to stop, remove its
  project ta-test-strategy-management, commit wip and push to task/T-I4-05. RESUME: read plans/T-I4-05.md step 3,
  check `docker ps -a --filter name=ta-test` (remove only ta-test-strategy-management if left), start a fresh step 3
  worker from the plan (brief ta-worktrees/T-I4-05-BRIEF.md), then steps 4-6 (step 6: AC-I4-15 per CR-T-I4-10-1 in
  the catalog), then the gate.

- 2026-11-27 22:35 T-I4-05 step 2 strategy-execution DONE (25f4d47): 16/16 (12 + common), 6 min 29 s, peak load 1.86,
  memory 607 MiB. AC-I3-11 stricter (no start window), fed with closed M5/H1 only (rule 4); AC-I3-12 whole range;
  NC-I2-07 requires `running` (old also accepted start_timeout). GATE REVIEW NOTE: NC-I1-05/NC-I2-04/NC-I3-07 merged;
  NC-I1-05's "not-ready" replaced by NC-I2-04's "stays healthy" (later iteration supersedes?) - check against the
  documents. NC-I2-06 error line from the container log (no Loki in a service set). Step 3 strategy-management started.

- 2026-11-27 21:50 T-I4-05 step 1 market-data DONE (a326295): set 22/22 (19 + common), 9 min 47 s, peak load 3.47
  (> owner 3, <= D-057 5), memory 499 MiB; selftest 0. Splits: NC-I3-01 (`make up` hint -> system), AC-I1-11 (page ->
  system; pace measured on Kafka, same thresholds), AC-I3-05/09/14, NC-I3-02. GATE REVIEW NOTE: AC-I3-02 "import
  container memory below its limit" not asserted (neither in the i3 test) - raise at the gate. Step 2
  strategy-execution started (Sonnet).

- 2026-11-27 21:10 OWNER DECISION on AC-I4-15 (CR-T-I4-10-1): the lint of the acceptance suite stays at the start of
  every set run (`tests/acceptance/lint.sh` in the acceptance image) and is covered by `make acceptance-all` at the
  gate; not added to `make lint`, not in CI. AC-I4-15 = `make lint` of services and tools. Documentation repository to
  record the CR and adjust the AC-I4-15 wording. Open item closed for T-I4-10.

- 2026-11-27 20:40 T-I4-04 ACCEPTED, PR 48 merged. Verifier (Haiku, b3919f4): selftest 0 (31, catalog complete), plan
  selects all 7 sets, unknown set exit 2 starting nothing, strategy-outcomes 6/6 (235 s incl. build), force-fail exit 1
  (5 passed, AC-I4-05 forced) and nothing left, SIGINT exit 130 and project gone in 18 s, make lint 0, working volumes
  unchanged. Host ports: confirmed by the set's own AC-I4-03 (asserts no published port; passed). LOAD: peak 5.23 in
  the run that built the images (owner rule < 3; D-057 peaks <= 5): T-I4-05 brief must limit load (build images in a
  separate locked step, lint once, low compose parallelism).

- 2026-11-27 20:00 T-I4-04 worker DONE (PR 48, b3919f4, CI 46050608078 green 5m50s): selftest 0 (31 tests, catalog
  complete with not-moved markers), strategy-outcomes set 6/6 in ~2m08s, peak load 2.82..3.37 (mypy lint at run start),
  memory ~446 MiB, force-fail and SIGINT leave nothing; plan selects all sets; unknown set exits 2. Lead review of the
  moved checks: AC-I3-11 storage part now exact list equality per strategy (stricter), NC-I2-05 storage part keeps
  "stored exactly once" with the worker down 10 x T; live-markers part stays for the system set. Verifier (Haiku) running.
  CR-T-I4-04-1 (guard pattern) fixed by the lead as T-I4-04a (PR 49).
  OPEN ITEM for T-I4-10: AC-I4-15 needs the acceptance suite's lint inside `make lint`; the `lint` target is outside the
  allowed paths of T-I4-04/05; the acceptance image is ~3.8 GB, so wiring it into CI's `make lint` needs care
  (CI disk, build time). Also: per-run mypy lint at set start pushes load above 3 for a short peak.

- 2026-11-27 19:00 MILESTONE: independent tasks accepted (T-I4-01, 02, 03, 07a, 02a), all merged; integration/i4 at
  cdf103d, warm-up green. T-I4-04 worker started. Note for the gate "Split accepted": service code changed besides
  T-I4-01..03 only by T-I4-07a (owner decision) and T-I4-02a (deploy script fix); both behaviour-neutral for i3 checks.

- 2026-11-27 19:00 T-I4-02 ACCEPTED, PR 45 merged. Worker: audit 0 (both PHP services audited separately, 6 advisories
  each fixed; 14 symfony/* patches, no line change, composer.json unchanged), lint 0, test 0, i3 fast set 24/24 PASS
  (2788 s); checkout v7.0.1 (node24, SHA checked by the lead), 0 Node.js 20 warnings. Cache miss: run 46027081947
  attempt 2 build step 163 s, only dev-strategy-management `composer install` rebuilt. Verifier (Haiku, at 4539a6a,
  merged with T-I4-03): audit 0, lint 0, test 0, locks and pins as reported; i3 fast set 24 PASS, 1 FAIL: NC-I3-01
  (make up did not print the import hint; market-data exited 2 six times and logged it). Lead analysis: race in
  deploy/wait-ready.sh (iteration 3 code, samples state, misses exit between restarts), unrelated to T-I4-02; accepted
  on that judgement. Fix T-I4-02a by the lead (PR 47, die events instead of state, reproduced old vs new).
  CI PR 45 on 4539a6a: run 46036406554 green 8m8s.

- 2026-11-27 17:15 T-I4-03 ACCEPTED: manual re-run of 46027295680 green (job 6m11s); verifier (Haiku): compose-check 0,
  negative on a copy without gateway `image:` exit 1 naming gateway (real file unchanged), `config --images` of the
  working project and ta-test identical, test-tools 0 (compose-check 19), lint-tools 0, only allowed paths. Lead review:
  ImageNameRule follows the existing rules. Host image list before the change in reports/T-I4-03.md (duplicates for the
  owner; none deleted). PR 46 merged. PR 45 re-run green (job 5m40s); T-I4-02 worker still verifying (acceptance).

- 2026-11-27 16:55 T-I4-01 ACCEPTED, PR 42 merged (32242f7). Verifier (Haiku): contracts, lint, test, compose-check,
  ci-cache-report, ci-cache-clean dry run all 0; audit 2 only from symfony (T-I4-02). CI: attempt 1 of 46023647165
  green 6m58s; manual attempt 2 (prescribed) green, build step 2m25s, job 5m15s, all layers CACHED, no download;
  report commit run 46025643721 green 7m7s. Cold build step 644 s / job 14m10s (46011540582). Deviations accepted:
  TOOLCHAIN_PREBUILT instead of a cache-hit docker build; tools/dev/lint.sh, test.sh one word each.
  T-I4-02 (Sonnet) and T-I4-03 (Haiku) started in parallel from 32242f7.

- 2026-11-27 16:20 OWNER DECISION on CR-T-I4-01-1: pull the `Timeframe` part of T-I4-07 forward. Done by the lead as
  T-I4-07a (PR 44: `Timeframe` gains M3, unit test; lint 0, test 0 with 264 passed; CI run 46022129202 green, 9m25s,
  old uncached CI). Merged (ea1f4ba). Verified by CI's full lint/test plus the lead's local service run; no separate
  verifying agent for a two-line change (deviation, recorded). `integration/i4` merged into task/T-I4-01 (3a7a2c7);
  PR 42 CI running; verifying agent (Haiku, mechanical) re-runs T-I4-01's local checks. The rest of T-I4-07 stays
  after the gate.

- 2026-11-27 15:40 T-I4-01 worker PARTIAL (PR 42, head 4872396). Cache works on real CI: build step cold 644 s / job 14m10s
  (run 46011540582), warm 152 s / job 5m23s (run 46013912671, first run of e710697, every vertex CACHED). Scratch PR 43
  failed at `Build toolchain images` naming dev-market-data, checks skipped, no retry; closed, branch deleted.
  Design: CI sets TOOLCHAIN_PREBUILT=1, Makefile only inspects the loaded tag (deviation from design rule 1 wording,
  same effect; accepted by the lead pending review). BLOCKER CR-T-I4-01-1: `integration/i4` itself fails `make test`
  (strategy-execution decoder vs the new M3 contract examples, owned by T-I4-07); rule 12 blocks every merge before
  T-I4-07. Question to the owner (docs session not reachable from this session). Manual warm re-run of the same commit
  postponed until the CR is decided (it would be red for the same cause).

- 2026-11-27 14:50 T-I4-01 worker started in ta-worktrees/T-I4-01. The 5-hour usage limit cannot be read by the lead from this session: owner asked to watch it or tell the lead the figure.

- 2026-11-27 14:40 Started. Branch `integration/i4` cut from `origin/main` (1d1aef8); first commit `5ef65b4`
  (package copied; `make contracts`: failures 0). Environment (D-053 rule 9): 15 GB free disk, 6 cores, 5 GiB RAM,
  load 0.1, no planned reboot known.
- Host lock: `ta-worktrees/heavy-i4.sh <label> <cmd>` (single slot, waits for load(1m) < 3, owner rule).
  Worker rules: `ta-worktrees/WORKER-RULES-i4.md`.
- Owner conditions (brief of 2026-11-27): report at 5 GB free disk or less; pause before 90 % of the 5-hour limit
  and tell the owner; D-069 no automatic CI retries, every CI failure and manual re-run reported and recorded below;
  never delete CI caches, images or volumes without consent; merge `integration/i4` into `main` only after the owner
  confirms AC-I4-16.

## Open items for the documentation repository (end of iteration)

Handed over by the owner to the documentation session (2026-11-30); docs issue #5 was deleted.

- CR-T-I4-09-1 + owner decision 2026-11-29: strategy-management does not check the main timeframe at its start; reword
  design-i3.md line 95 and the strategy-management part of AC-I4-11.
- CR-T-I4-10-4 (selection of contracts/*.md).
- CR-T-I4-10-2 (AC-I4-12 test fixed by the lead) and CR-T-I4-10-3 (AC-I3-09 known intermittent defect, for the
  next iteration).
- CR-T-I4-* not yet in the register: 01-1, 04-1, 05-1, 05-2, 10-1, 09-1; CR-T-I4-05-2 needs NC-I2-07 in acceptance.md.

## Task status

| Task | Status | Branch / PR | Notes |
| --- | --- | --- | --- |
| T-I4-07a | ACCEPTED, merged (owner decision on CR-T-I4-01-1) | PR 44 | |
| T-I4-01 | ACCEPTED, merged | task/T-I4-01, PR 42 | first, alone; warm re-run done by the lead |
| T-I4-02 | ACCEPTED, merged (NC-I3-01 race judged unrelated; fix T-I4-02a) | | after 01 |
| T-I4-03 | ACCEPTED, merged |
| T-I4-02a | ACCEPTED, merged (CI 46044037994 green) | PR 47 | NC-I3-01 re-checked in the next acceptance run | | after 01, parallel to 02 |
| T-I4-04a | ACCEPTED, merged (CI 46051550249 green) | PR 49 | CR-T-I4-04-1 |
| T-I4-04 | ACCEPTED, merged | PR 48 | task/T-I4-04 | agent that wrote no services |
| T-I4-05 | steps 1-4 done (0c85685); DONE by workers, PR 50 green; gate verification running | task/T-I4-05 | steps per set, fresh worker per step; brief ta-worktrees/T-I4-05-BRIEF.md |
| T-I4-05b | DONE, merged (PR 57) | task/T-I4-05b | CR-T-I4-05-1 option 1 (web freshness timer) |
| Gate "Split accepted" | PASSED 2026-11-29 (system re-run) | | acceptance-all on i3 services, CATALOG complete, durations |
| T-I4-06 | ACCEPTED, merged (PR 61) | task/T-I4-06, PR 61 | task/T-I4-06 | after the gate |
| T-I4-07 | ACCEPTED, merged (PR 59) | task/T-I4-07 | after the gate |
| T-I4-08 | ACCEPTED, merged (PR 58) | task/T-I4-08 | after the gate |
| T-I4-09 | ACCEPTED first part, merged (PR 60); pass part at integration | task/T-I4-09 | after the gate; agent that wrote no services |
| T-I4-10 | DONE (PR 63, 64; owner accepted) | | lead |
| AC-I4-16 (owner) | ACCEPTED 2026-11-30 | PR 65 | merged into main |

## CI failures and manual re-runs (D-069)

| Date | PR / branch | Run id | Failed step | Cause | Action |
| --- | --- | --- | --- | --- | --- |
| 2026-11-27 | PR 42 (f544617) | 46011540582 | Unit tests | base red: strategy-execution decoder rejects M3 contract examples (CR-T-I4-01-1) | none, CR to the owner |
| 2026-11-27 | PR 42 (e710697) | 46013912671 | Unit tests | same | none |
| 2026-11-27 | PR 43 scratch | 46013959693 | Build toolchain images | intended broken package (T-I4-01 verification) | PR closed unmerged |
| 2026-11-27 | PR 42 (3a7a2c7) | 46023647165 | none (green, 6m58s) | manual re-run of an unchanged commit, prescribed by T-I4-01 verification and AC-I4-17 (warm cache) | re-run by the lead (attempt 2) |
| 2026-11-27 | integration/i4 push (32242f7) | 46026758550 | (cancelled) | warm-up build cancelled by concurrency: the lead pushed a state-file commit (6bfd53f) to integration/i4 | lead process fix: no lead pushes to integration/i4 while its warm-up runs; PRs opened after the warm-up is green |
| 2026-11-27 | PR 45 (T-I4-02) | 46027081947 | Build toolchain images (dev-strategy-management) | outside the code: pecl.php.net HTTP 500 for amqp-2.1.2; cold cache because the base warm-up had not finished | re-run by hand (--failed) by the lead after warm-up 46026795622 was green |
| 2026-11-27 | PR 46 (T-I4-03) | 46027295680 | Build toolchain images (dev-strategy-management) | outside the code: cannot download pecl/rdkafka; same cold-cache cause | re-run by hand (--failed) by the lead after warm-up 46026795622 was green |

## Disk log

| When | Free | Event |
| --- | --- | --- |
| 2026-11-27 14:35 | 15 GB | start |
| 2026-11-27 15:40 | 14 GB | after T-I4-01 local lint/test |
