# Iteration 3 build: state

Lead state file (D-053). Newest entry first. Package 1.2.0, docs commit fb5759d.

## Started 2026-11-20

- Branch `integration/i3` cut from `main`; first commit `048415c` (package copied, `make contracts`: 0 failures).
- Owner conditions: free disk ~17 GB at start (package threshold 20 GB; owner allows). Check `df -h /` after every Docker
  configuration change, image build or pull. At 5 GB free or less: stop heavy jobs at once and tell the owner.
  Delete nothing (no prune, images, volumes, build cache, worktrees) without asking.
- Host lock: `heavy.sh <label> <cmd>` in the notes folder (two slots, load <= 4 before start). Load target avg 1 min <= 4, peaks <= 5.
- Plan: T-I3-01 alone first (Compose), merge; then pairs 02+04, 03+05; integration 06; acceptance 07 (agent that wrote no
  services); 08 by lead. Verification by a fresh verifying agent per task.

- 2026-11-20 lead error: branch was first cut from a stale local `main` (i1). Fixed by merging `origin/main` (5860ea0) into
  `integration/i3` (`7fcb798`, package files kept, `make contracts` ok). First worker attempts of T-I3-01/04 stopped BLOCKED, no code lost; relaunched.

## Task status

| Task | Status | Branch / PR | Notes |
| --- | --- | --- | --- |
| T-I3-01 | pending | | |
| T-I3-02 | pending | | |
| T-I3-03 | pending | | |
| T-I3-04 | pending | | |
| T-I3-05 | pending | | |
| T-I3-06 | pending | | |
| T-I3-07 | pending | | |
| T-I3-08 | pending | | |

## Disk log

| When | Free | Event |
| --- | --- | --- |
| 2026-11-20 15:10 | 17 GB | start |
