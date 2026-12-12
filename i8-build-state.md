# Iteration 8 build state
Lead: Claude Sonnet 5.5   Branches: `integration/i8` (code, worktree `../ta-worktrees/i8-int`), `records/i8` (records, main copy)   Updated: 2026-12-12

## Order
Plan: `plans/lead-i8.md`. Briefs: `plans/briefs/T-I8-*.md`, `_common-i8.md`. Logs `/tmp/ta-i8/<brief>/`. Worktrees
`../ta-worktrees/<brief>`. Decision logs `reports/i8/<brief>/`; incidents `reports/i8/incidents.md`.

## Status
Merged into integration/i8 (6d7a127, push CI green): 07-1 (#95), 01-1 (#96), 02-1 (#97), 03-1 (#98), 05-1 (#99), 04-1 (#100).
AC-I8-11 PASS (owner confirmed the message; bot files in secrets/work/). Use `make owner-message` from ../ta-worktrees/i8-int.
06-2 DONE (task/T-I8-06-2 e1e861c, contains 06-1; s-e dev PASS 19/19), not yet verified or merged.
07-3 running: web and gateway dev runs on task/T-I8-07-2 (stacks are its own).

## Background
Collector `LOAD_TAG=i8` (pid 1732). Lead monitors `make load-wait-critical`, `make usage-wait-stop`
(logs `/tmp/ta-i8/lead/`); a new session restarts them.

## Owner
Log directories and `secrets/work/` agreed. Bot files after T-I8-02 is merged.

## Next step
After 07-3: verifier of 07-2/07-3, then 06: branch task/T-I8-06 from task/T-I8-06-2 (+ integration), T-I8-06-V on Haiku
(check every success line against logs), PRs and merges one at a time. Then T-I8-08 (AC-I8-20: market-data, s-e, gateway,
web; one dev stack start with new secrets; AC-I8-21; reports; records to main after acceptance; cleanup).
Ask the owner later: delete old secret files (deploy/secrets/, ~/.claude/ta-dev) after merge to main (findings 7).
