# Decision log, lead, iteration 9 (times UTC)
2026-12-14T11:57:53Z lead: owner approved log directories reports/i9/<brief>/ and reports/i9/incidents.md.
2026-12-14T11:57:53Z lead: load collector and monitors were not running at session start; started (tag i9); not an incident (start succeeded).
2026-12-14T12:02:14Z lead: paused replay refuses the import like running (brief 03-1), else import over a paused replay.
2026-12-14T12:02:14Z lead: no code change expected in strategy-execution for the pause; a test decides (brief 04-1).
2026-12-14T12:02:14Z lead: wait-for --pr means the PR head run; after a merge --commit.
2026-12-14T12:02:14Z lead: T-I9-00 done; development starts in a new session (memory rule).
2026-12-14T12:11:51Z lead: owner asked to clean the old copies; removed 14 clean worktrees of iteration 5, kept local and remote branches.
2026-12-14T12:12:39Z lead: wave 1 started (T-I9-01-1, T-I9-03-1, T-I9-04-1, Sonnet); usage 20 %, disk 12 GB.
2026-12-14T12:22:08Z lead: PR 104 (T-I9-01) merged after green CI and 01-V PASS; TD-19 unreachable in service: fix kept, finding 3.
2026-12-14T12:39:37Z lead: PR 105 (T-I9-02) merged after green CI and 02-V PASS; T-I9-02 accepted: CI waits by wait-for ci-run only from now.
2026-12-14T12:57:42Z lead: 05-2: AC-I9-17(b) input H4 bypasses only details.timeframe validation (option A); web MarkerVisibility fix goes to the 05-1 worker when a slot is free.
2026-12-14T13:34:20Z lead: PAUSE at 92 % of the 5 h limit; no worker or stack running; resume after the window resets (16:55 CET).
2026-12-14T15:02:12Z lead: Owner: update gateway lock for cross-spawn now (commit in the T-I9-05 PR); tar deferred, tech debt to take up 2026-12-21.
2026-12-14T15:56:23Z lead: RESUME after the window reset. cross-spawn lock update committed on task/T-I9-05-1. Heavy runs: 03-2, then 05-2 (fresh worker).
2026-12-14T17:36:57Z lead: PR 106 (T-I9-04) merged after green CI and 04-V PASS.
2026-12-14T18:23:47Z lead: PR 107 (T-I9-03) merged after green CI and 03-V PASS; CATALOG conflict resolved by keeping each task's rows.
2026-12-14T18:51:44Z lead: PR 108 (T-I9-05) merged after green CI and 05-V PASS. All tasks T-I9-01..05 are on integration/i9; T-I9-06 next.
2026-12-14T18:53:13Z lead: Milestone: integration done (1905d83). Handover to a new lead session for T-I9-06.
