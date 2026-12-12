# Plan lead-i8 (T-I8-00 .. T-I8-08)
Agent: lead, Claude Sonnet 5.5   Started: 2026-12-12   Branches: `integration/i8` (code), `records/i8` (records)

## Context collected
- Package 1.5.0 on `origin/integration/i8` be5829c; iteration 7 finished (`main` 017cc0a).
- Trackers: collector `LOAD_TAG=i8` (pid 1732); `load-wait-critical`, `usage-wait-stop` started by the planning session
  (the new session restarts them). Disk 11 GB free. `api.telegram.org` reachable from host and a tools container (302).
- Owner: decision logs: each agent has its own directory `reports/i8/<brief-id>/` (lead: `reports/i8/lead/`), named in its
  brief; incidents `reports/i8/incidents.md`. Directory of work secrets: `secrets/work/`. Bot files
  `secrets/work/telegram_bot_token`, `telegram_chat_id`: the owner places them after T-I8-02 is merged.
- AC-I8-01 PASS on d7ac7e0: `make contracts` failures 0, `make acceptance-selftest` 76 passed.
- Facts that differ from the package: TD-15 looks already met in code (brief 05-1); AGENTS.md gives no new fact.
- `gateway`, `strategy-management`, `strategy-outcomes`: design-i8 expects no code change (checked there on 017cc0a; the
  only commit since is the package, no code).

## Order and steps
- [x] 1. T-I8-00: rows, pin, plan, briefs - done 2026-12-12
- [x] 2. Wave 1: T-I8-01-1 first; T-I8-06-1, T-I8-07-1 beside it (start in steps, usage check) - merged branches verified
- [x] 3. Wave 2: T-I8-02-1 (alone on stacks); 06-2, 07-2 write (no runs) - AC-I8-04..06, NC-I8-01, 02
- [x] 4. Wave 3: T-I8-03-1 and 05-1; then 04-1; then the runs of 06-2, 07-2 - one stack at a time
- [x] 5. Owner gate: bot files; lead sends the test message (AC-I8-11); from then on the lead uses the tool
- [x] 6. T-I8-08: AC-I8-20 (market-data, strategy-execution, gateway, web, one at a time), one start of the whole dev stack
  with the new secrets, AC-I8-21, reports, records to main after acceptance, cleanup
Steps 2-5 done 2026-12-12. Step 6: runs, checks and reports done; accepted by the owner 2026-12-12; code and records to main by one PR (owner), cleanup done.
Merges: PR per task branch into `integration/i8`, merged on green CI; merges one at a time (`Makefile`, `CATALOG.md`,
`tools/README.md` are shared). Verifier (brief T-I8-V) before each merge.

## Traceability
| Requirement | Brief |
| --- | --- |
| Tool descriptions (TD-18), AC-I8-02, 03 | 01-1, 01-V |
| Secrets (BL-5), AC-I8-04..06, NC-I8-01, 02 | 02-1 |
| Messages (BL-1), AC-I8-07, 08, NC-I8-03; AC-I8-11 | 03-1; lead |
| TD-16, AC-I8-09 | 04-1 |
| TD-12, TD-15, AC-I8-10, 12 | 05-1 |
| TD-17, marker fields, AC-I8-13, 14 | 06-1, 06-2 |
| web presentation, AC-I8-15..18, NC-I8-04 | 07-1, 07-2 |
| acceptance of web (CR-T-I7-06-2), AC-I8-19 | 07-2 |
| AC-I8-01 | lead (done) |
| AC-I8-20, 21 | lead |

## Checks: stubs and old checks they depend on
| Check | Stubs / helpers | Old checks |
| --- | --- | --- |
| AC-I8-12 | market-data set, `market-data-log` host op | AC-I7-01 (`REQUEST_FIELDS`) |
| AC-I8-13 | strategy-execution stubs, stream of the oracle | AC-I7-08 |
| AC-I8-15..18, NC-I8-04 | web stubs (event store, live push), `webset.py`, hidden test ids | AC-I7-13, NC-I7-01 |
| AC-I8-19 | same | the 14 checks of design-i8 "web" item 5 |
| AC-I8-05, 06, NC-I8-01, 02 | run-set.sh secrets, guards' unit tests | tools/stack tests, AC-I6 guards |
| AC-I8-07, NC-I8-03 | fake Bot API in the unit tests | - |
| AC-I8-09 | real dev stack | AC-I7-03 (registry) |

## Item 5 of the planning duty
Every requirement maps to a brief (table above). Parallel write sets: 01-1 (md, help comments) / 06-1
(strategy-execution) / 07-1 (web) do not overlap; 02-1 (Makefile, tools, deploy, run-set, set secrets places) runs beside
06-2 (s-e set) and 07-2 (web set): the only overlap is secrets lines in `sets/**`, so 02-1 merges first and 06-2/07-2
rebase. 03-1 and 04-1 are serialized (Makefile, tools list). Heavy jobs have log paths `/tmp/ta-i8/<brief>/`.

## Decisions of the lead
Names: `tools/owner-message/`, `make owner-message`. Secrets root = main working copy of any worktree (brief 02-1).
Test hooks of web (07-1 item 4). Counter definitions and metric names (06-1). All workers Sonnet (trial: verifier T-I8-06-V on Haiku), at most 3 at once
(owner: no Opus; usage thresholds).

## Deviations
none

## Trial of a cheaper verifier (owner, 2026-12-12)
T-I8-06-V runs on Haiku by its own brief. The lead checks every success line of its report against the logs (`grep`).
A false PASS, a missed failure, a changed file or a broken rule: back to Sonnet for all verifiers, and a row in the
findings. The result of the trial is a row in the findings either way.
