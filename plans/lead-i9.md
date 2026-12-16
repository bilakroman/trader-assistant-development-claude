# Plan lead-i9 (T-I9-00 .. T-I9-06)
Agent: lead, Claude Sonnet 5.5   Started: 2026-12-14   Branches: `integration/i9` (code), `records/i9` (records)

## Context collected
- Package 1.6.0 on `integration/i9` 9641299 from `main` 32c20fb. CI of the package push 49278822915: success.
- Trackers were not running: collector started (`LOAD_TAG=i9`), `load-wait-critical` and `usage-wait-stop` started by the
  planning session (the new session restarts them). Usage at start 11 % of 5 h. Disk 11 GB free.
- Owner approved: decision logs `reports/i9/<brief-id>/decisions.md`, lead `reports/i9/lead/`, incidents
  `reports/i9/incidents.md`.
- AC-I9-01 PASS on 1e91b23: `make contracts` failures 0, `make acceptance-selftest` 76 passed.
- 14 worktrees of iteration 5 in `.claude/worktrees/`: removed with the owner's consent, branches kept (findings 2).
- Facts that differ from or add to the package:
  - the importer of `market-data` refuses only a `running` replay: a paused one would be imported over (brief 03-1);
  - AC-I9-05 as written also matches `AGENTS.md` (protected; its transitional sentence) and history files (findings 1);
  - AC-I9-12: by reading `structure_run.py` no code change is needed; a test shows it (brief 04-1);
  - TD-19: cause confirmed by reading (`on_history` drops the returned drafts); the test comes first;
  - `.gitignore` did not ignore `transcripts/` (added in 1e91b23, AC-I9-20).

## Decisions of the lead (implementation level)
- Catalogue rows first as `gate`/`tool`; each set-test brief refines its own rows.
- `wait-for ci-run --pr` = the run of the PR head; after a merge `--commit <merge sha>`.
- Log tool: `tools/agent-log`, `make agent-log LOG= AUTHOR= TEXT=`, relative LOG against the main copy.
- `paused` refuses the import like `running`.
- `data-testid` `replay-pause`, `replay-paused`; labels "Pause", "Resume", "Replay paused".
- All workers and verifiers Sonnet, at most 3 at once, started in steps, `make usage-check` before each.

## Order and steps
- [x] 1. T-I9-00: rows, pin, records branch, plan, briefs, state file - done 2026-12-14
- [x] 2. Wave 1: T-I9-01-1, T-I9-03-1, T-I9-04-1 - done 2026-12-14
- [x] 3. 01-V, PR and merge of 01 - done 2026-12-14 (PR 104)
- [x] 4. Wave 2: 02-1, 05-1, 04-2, 03-2 - done 2026-12-14; dev runs one at a time
- [x] 5. 02-V, 03-V, 04-V; PR and merge of 02, 04, 03 - done 2026-12-14 (PR 105, 106, 107)
- [x] 6. 05-2 (runs by 05-3), 05-V, PR and merge of 05 - done 2026-12-14 (PR 108)
- [ ] 7. (done except: merge to main on the owner's word, then cleanup) T-I9-06: warm-up of the CI cache by one full run, AC-I9-18 (market-data, strategy-execution, gateway, web, one at a
  time), live check AC-I9-19, transcripts (AC-I9-20), reports, records to main after acceptance, cleanup
Merges: PR per task into `integration/i9` (acceptance branches 03-2, 04-2, 05-2 go in the PR of their task), merged on
green CI, one at a time. CI wait: `make ci-wait PR=<n>` until 02 is accepted, then `wait-for ci-run` alone.

## Traceability
| Requirement | Briefs | Verifier |
| --- | --- | --- |
| BL-6, AC-I9-02, NC-I9-04 | 01-1 | 01-V |
| TD-22, TD-23, AC-I9-03..05 | 02-1 | 02-V |
| BL-8 market-data, AC-I9-07..09, 16, NC-I9-01 | 03-1, 03-2 | 03-V |
| TD-20, AC-I9-06 | 03-1 | 03-V |
| BL-7, TD-19, AC-I9-10..12 | 04-1, 04-2 | 04-V |
| BL-8 gateway/web, TD-21, AC-I9-13..15, 17, NC-I9-02, 03 | 05-1, 05-2 | 05-V |
| AC-I9-01 | lead (done) | |
| AC-I9-18..20 | lead (T-I9-06) | verifier per service for 18 |

## Checks: stubs and old checks they depend on
| Check | Stubs / helpers | Old checks |
| --- | --- | --- |
| AC-I9-07..09, 16, NC-I9-01 | market-data set, `ops.sh` restart, CSV fixtures | AC-I3-04..10 (replay, restart) |
| AC-I9-10, 12 | strategy-execution set publisher and history stub | AC-I7-08, AC-I8-13 |
| AC-I9-13, NC-I9-03 | gateway set stub market-data (`stubs/roles.py`) | AC-I3-04 (source proxy), access checks of `test_a_access` |
| AC-I9-14, 15, NC-I9-02 | web stub gateway (source, pause, feed) | AC-I3-08, NC-I3-02 (finished) |
| AC-I9-17 | web stub events | AC-I8-16..18 |
| AC-I9-11 | unit rig of `test_market_structure_run.py` | NC-I7-02 |
| AC-I9-02..05 | fake GitHub, temp directories | tools tests of `wait` |
The contract 1.6.0 adds two protected routes: the gateway set may fail on `integration/i9` until 05-1 is merged.

## Item 4 of the planning duty
Every requirement maps to a brief (table above). Parallel write sets: 01-1 (`tools/agent-log`, tool lists) / 03-1
(`market-data`) / 04-1 (`strategy-execution`) do not overlap; the shared files `Makefile`, `tools/README.md`,
`elements.toml` are changed by 01-1, then 02-1 and the `GO_IMAGE` line of 03-1, merged one at a time; `CATALOG.md` rows
are per brief. Heavy jobs have log paths `/tmp/ta-i9/<brief>/`; dev runs and images one at a time.

## Deviations
none
