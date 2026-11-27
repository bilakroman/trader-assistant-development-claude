# Iteration 3 build: state

Lead state file (D-053). Newest entry first. Package 1.2.0, docs commit fb5759d.

## Started 2026-11-20

- 2026-11-24 ITERATION ACCEPTED: AC-I3-17 confirmed by the owner, secrets rotated, PR 37 merged into main (1b17d02). 2026-11-27: results recorded (reports, documentation repository); this file is closed.

- 2026-11-24 evening: all tasks T-I3-01..08 done; final `make acceptance` PASS, `make acceptance-regression` PASS; AC-I3-19 on one file done; summary and resources reports written. Only the owner's AC-I3-17 and the secret rotation remain; see plans/lead-i3.md 'State at the owner's VM restart'. Owner restarts the VM here.

- 2026-11-23 T-I3-06 merged (ac8687b). Next: T-I3-07 acceptance tests by an agent that wrote no services. Disk 15G free, load ~2.4.

- Branch `integration/i3` cut from `main`; first commit `048415c` (package copied, `make contracts`: 0 failures).
- Owner conditions: free disk ~17 GB at start (package threshold 20 GB; owner allows). Check `df -h /` after every Docker
  configuration change, image build or pull. At 5 GB free or less: stop heavy jobs at once and tell the owner.
  Delete nothing (no prune, images, volumes, build cache, worktrees) without asking.
- Host lock: `heavy.sh <label> <cmd>` in the notes folder (two slots, load <= 4 before start). Load target avg 1 min <= 4, peaks <= 5.
- Plan: T-I3-01 alone first (Compose), merge; then pairs 02+04, 03+05; integration 06; acceptance 07 (agent that wrote no
  services); 08 by lead. Verification by a fresh verifying agent per task.

- 2026-11-20 lead error: branch was first cut from a stale local `main` (i1). Fixed by merging `origin/main` (5860ea0) into
  `integration/i3` (`7fcb798`, package files kept, `make contracts` ok). First worker attempts of T-I3-01/04 stopped BLOCKED, no code lost; relaunched.

- 2026-11-20 T-I3-04: worker DONE (PR 28, 0f7c49b). Fresh verifier: local test/lint of gateway and strategy-management green
  (240 / 282 tests). PR CI red ONLY because `make test-strategy-management`... no: `test-strategy-execution` unit tests fail against
  contract set 1.2.0 (H1 timeframe, new candle examples) - this is T-I3-03 scope, not T-I3-04. Rule 12: no merge on red, so
  merge order is driven by CI: T-I3-03 first (or with 01), then rebase the rest. `make test` stops at the first failing
  service, so further red services (market-data, web) may show up after that.

- 2026-11-20 T-I3-01: worker DONE (PR 29, d96b91b); fresh verifier: compose-check 0, lint 0, test stack ready, working volumes unchanged,
  guard refuses the working project. CI red only for the same strategy-execution tests (T-I3-03 scope). CR-T-I3-01-1 (acceptance
  host ports) is handled in T-I3-07 (its allowed paths). Verifier's `make clean-test` also removed the T-I3-03 worker's `ta-test-03`
  stack (by design, clean-test removes all ta-test*): rule - no verifier runs clean-test while a worker owns a ta-test* project.
  Load peaked 10 on teardown; new workers wait for load < 4.

- 2026-11-20 INCIDENT (lead error): first commit 048415c (`git add -A` on a branch cut from stale main without the .gitignore rule)
  added the REAL working-stack secret files `deploy/secrets/*` (21 files, not *.example) and they were pushed to the PRIVATE
  GitHub repo (branches integration/i3, task/T-I3-01, -03, -04). AGENTS.md rule 6 violated. Contained: files untracked in the
  next commit (kept on disk). History still holds them. Owner decision needed: history rewrite (force push) and/or rotating
  the secrets (`make secrets`). Nothing deleted or rewritten without the owner's word.

- 2026-11-20 OWNER DECISION: rotating the secrets is enough (no history rewrite). Rotation = new `deploy/secrets/*` (`make secrets`
  after the old files are moved away) AND recreating the working stack's volumes (postgres, kafka, rabbitmq, grafana keep the old
  passwords) AND `make set-password` by the owner (his own password). Destructive for the working stack's data, so it is scheduled
  with the owner's acceptance run (AC-I3-17: `make clean` + fresh `make up` in replay mode needs fresh volumes anyway). Until then the
  stack is not running; ports bind to 127.0.0.1; the repository is private. Test stacks use throwaway secrets, unaffected.

## Task status

| Task | Status | Branch / PR | Notes |
| --- | --- | --- | --- |
| T-I3-01 | ACCEPTED, merged | PR 29 | |
| T-I3-02 | ACCEPTED, merged (batch publish deviation accepted; Makefile targets import-histdata, replay-reset go to T-I3-06) | PR 32 | CI composer flake, 3rd run green |
| T-I3-03 | ACCEPTED, merged (memory check moved to T-I3-06) | PR 30 | |
| T-I3-04 | ACCEPTED if CI passed (see git log) | PR 28 | conflict in compose resolved by lead |
| T-I3-05 | ACCEPTED, merged | PR 31 | derive-env.sh redundant with web entrypoint: tidy in T-I3-06 |
| T-I3-06 | ACCEPTED, merged (verifier: test, lint, compose-check, integration, integration-replay all 0; CI green). Defects fixed: data_rewound missing in strategy-management and gateway (T-I3-04) | PR 33 | replay on fixtures ran at 20 candles/s, not 100; load peaked 9 on replay bring-up |
| T-I3-07 | ACCEPTED, merged (PARTIAL report: harness defects fixed in PR 36; service defects fixed in PR 35) | PR 34 | fast set 32 min against 15 |
| T-I3-08 | DONE by the lead: fixes PR 35, 36; final acceptance and regression PASS; AC-I3-19 on one file; reports | PR 35, 36, 37 | |

## Disk log

| When | Free | Event |
| --- | --- | --- |
| 2026-11-20 15:10 | 17 GB | start |
