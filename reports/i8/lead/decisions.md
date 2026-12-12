# Decision log: lead
| Time (CET, 2026-12-12) | Decision | Reason |
| --- | --- | --- |
| 14:16 | started load collector LOAD_TAG=i8, load and usage monitors | D-095 item 4 |
| 14:2x | asked the owner for the log directory and the work secrets directory; stopped until the log directory was agreed | design-i8 planning duty 0 |
| 14:3x | logs: own directory per agent under `reports/i8/`, in the main copy, committed by the lead | owner |
| 14:4x | work secrets `secrets/work/`; `/secrets/` added to `.git/info/exclude` | owner; records/i8 has no ignore rule yet |
| 14:4x | catalogue rows as `gate` rows first; briefs with set tests turn them into set rows | self-check needs tests for set rows |
| 14:5x | briefs: Sonnet only, web code and web checks by different agents, secrets root = main copy | owner; D-053; design-i8 "Secrets" |
| 14:36 | verifier T-I8-06-V on Haiku as a trial, own brief with success lines; others stay on Sonnet | owner; weak control is the risk |
2026-12-12 14:39 CET: lead session started; push CI of d7ac7e0 green (run 48980002928), usage 33 %; monitors load-wait-critical and usage-wait-stop restarted.
2026-12-12 14:39 CET: start T-I8-01-1, 06-1, 07-1 together on Sonnet; reason: write sets do not overlap, usage below thresholds.
2026-12-12: T-I8-07-1 report DONE (5566773), sweep clean; start verifier on Sonnet.
2026-12-12: T-I8-06-1 DONE (6d39275); sweep lists only its own 'tail -3', not a leftover. Finding on_history: recorded (findings 2), not fixed, outside the tasks.
2026-12-12: write set of T-I8-07-2 widened by tests/acceptance/acceptance/browser.py (additive); reason: hidden lists marker-colours/-tooltips need reading; no other brief writes it.
2026-12-12: owner decided: on_history (findings 2) is a possible bug, fix in a later iteration.
2026-12-12: T-I8-06-2 PARTIAL as intended (3f08f1d, not run on a stack); acceptance run after T-I8-02.
2026-12-12: T-I8-01-1 DONE (e2cd69c); findings 3-6 recorded; audit is non-blocking in CI. Start verifier 01-1-V.
2026-12-12: T-I8-07-2 PARTIAL as intended (151c1a3); web and gateway runs after T-I8-02.
2026-12-12: T-I8-01-1-V PASS (sample); lead fixed one row reference; PR #96.
2026-12-12 15:0x: PR #96 merged (41b55bf); start T-I8-02-1 alone on stacks, Sonnet.
2026-12-12: write set of T-I8-02-1 widened by tests/acceptance/measure-check.sh (mask secrets, NC-I8-02).
2026-12-12: T-I8-02-1 DONE (4004cc0), sweep checked; start verifier 02-1-V.
2026-12-12: T-I8-02-1-V PASS; PR #97 opened, no secret files in the diff (names checked).
2026-12-12: PR #97 merged (6274c35), compose-check ok; start T-I8-03-1 and 05-1; stacks: only 05-1.
2026-12-12: T-I8-03-1 DONE (1a4ead5); start verifier 03-1-V.
2026-12-12: T-I8-03-1-V PASS with two minor findings (tracebacks); sent back to the worker to fix.
2026-12-12: T-I8-03-1 findings fixed (99a0ed7); PR #98.
2026-12-12: T-I8-05-1 DONE (9d0d84e); start verifier 05-1-V (stacks) and 04-1 code without stack.
2026-12-12: agreed with T-I8-04-1: shared services named in SERVICES= are not force-recreated (AGENTS 'Rules of the tools' 8); check design-i8 TD-16 wording in review.
2026-12-12: T-I8-04-1 PARTIAL (f192fea), code and unit tests; real check after 05-1-V frees the stacks.
2026-12-12 16:3x: owner gave the bot token in the session; saved to secrets/work/ with the chat id (mode 600); test message sent (AC-I8-11), waiting for the owner's confirmation of receipt.
2026-12-12: owner confirmed the test message arrived: AC-I8-11 PASS. From now on the lead uses make owner-message (from the worktree i8-int) by AGENTS 'Telling the owner'.
2026-12-12: T-I8-05-1-V PASS; PR opened; T-I8-04-1 resumed for the real check.
2026-12-12: T-I8-04-1 DONE (18f8aaa); start verifier 04-1-V.
2026-12-12: T-I8-04-1-V PASS; PR opened; T-I8-06-2 resumed for the dev acceptance run (stacks its own).
2026-12-12: T-I8-06-2 DONE (e1e861c, s-e dev PASS 19/19); start fresh worker T-I8-07-3 for web/gateway runs (old one at 196k); then T-I8-06-V.
2026-12-12: T-I8-07-3 DONE (c170c06): web 31/0, gateway 23/0 on first run; start verifier 07-2-V.
2026-12-12: T-I8-07-2-V PASS; PR for 07-2; T-I8-06-V after its merge (keeps CATALOG conflicts out).
2026-12-12: PR #101 merged (014f577); task/T-I8-06 = 06-2 + integration, merged clean (01f6cb4); start T-I8-06-V on Haiku.
2026-12-12 18:08: T-I8-06-V (Haiku) report cross-checked with logs: true; PR for task/T-I8-06.
2026-12-12: PR #102 merged (1d0c7cc), all tasks on integration/i8; start T-I8-08 runs by one script (AC-I8-20, dev stack), logs /tmp/ta-i8/T-I8-08/.
2026-12-12 19:05: T-I8-08 runs all PASS; AC-I8-21 PASS by the diff; reports written; monitors stopped; stop for the owner's acceptance.
2026-12-12: owner: collect everything into the iteration branch and merge by one pull request (acceptance and «вливай»); records/i8 merged into integration/i8 instead of a separate records PR.
