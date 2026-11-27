# Iteration 4 build: state

Lead state file (D-053). Newest entry first. Package 1.3.0, docs commit 88443fb.

## Log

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

## Task status

| Task | Status | Branch / PR | Notes |
| --- | --- | --- | --- |
| T-I4-01 | worker running (Sonnet; complexity simple, CI cache wiring needs care) | task/T-I4-01 | first, alone; warm re-run done by the lead |
| T-I4-02 | not started | | after 01 |
| T-I4-03 | not started | | after 01, parallel to 02 |
| T-I4-04 | not started | | agent that wrote no services |
| T-I4-05 | not started | | steps per set, fresh worker per cycle |
| Gate "Split accepted" | open | | acceptance-all on i3 services, CATALOG complete, durations |
| T-I4-06 | not started | | after the gate |
| T-I4-07 | not started | | after the gate |
| T-I4-08 | not started | | after the gate |
| T-I4-09 | not started | | after the gate; agent that wrote no services |
| T-I4-10 | not started | | lead |
| AC-I4-16 (owner) | open | | then merge into main |

## CI failures and manual re-runs (D-069)

| Date | PR / branch | Run id | Failed step | Cause | Action |
| --- | --- | --- | --- | --- | --- |

## Disk log

| When | Free | Event |
| --- | --- | --- |
| 2026-11-27 14:35 | 15 GB | start |
