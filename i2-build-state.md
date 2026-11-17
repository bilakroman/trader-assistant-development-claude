# Iteration 2 build: state

## Checkpoint 2026-11-17 06:35 UTC (latest)

- DISK: the root file system (37 GB) reached 100 % at 06:28 UTC (Docker images 12 GB, build cache 13.9 GB). The lead
  freed 4 GB with `docker builder prune -f` (unused build cache only); now 3.7 GB free (90 %). Removing old images was
  denied by the permission classifier: the owner decides. Risk for T-I2-02 (new images), T-I2-04, T-I2-10.
- T-I2-05 ACCEPTED, PR #11 merged (Sonnet worker, 54 min, ~342k tokens). Lead re-ran under the lock: `make lint`,
  `make test`, `make audit`, `make clean`/secrets/`make up` (10 containers healthy), `make compose-check`,
  `make integration-strategy-outcomes` (11 tests, 36 assertions): all exit 0. Empty-run REST answer valid. Memory after
  5 min: strategy-outcomes 91 MiB / 160 (worker measured 36: differs, re-measure in T-I2-09), worker 20 / 96.
  CI green (6 min 28 s) before the merge. `make compose-check` after the merge: ok.
- CR-T-I2-05-1 (open, informational): `event_id` of the contract example is not the UUIDv5 of rule 2 of `streams.md`.
- T-I2-05 deviations to carry into the summary: own migration runner instead of Doctrine Migrations; Monolog without
  the bundle; `ON CONFLICT DO NOTHING` without a conflict target; `details` as jsonb (key order not kept); FrankenPHP
  `setcap -r`; Makefile changed outside allowed paths (SERVICES, integration secrets mount, audit skips vendor/).
- Running: Sonnet workers T-I2-03 (`task/T-I2-03`, from `7f09b87`) and T-I2-04 (`task/T-I2-04`, from `ce80927`).
- Next: verify 03 (rebase on integration first), then 04 (line-by-line review against `contracts/commands.md`), start
  02 when a worker slot frees, then 06 + 08, 07.

## RESUMED 2026-11-17 05:25 UTC (latest)

- Owner said "continue" after the reboot (relayed by the documentation session). No stop deadline now.
- Running: Sonnet workers T-I2-03 (`ta-worktrees/T-I2-03`, `task/T-I2-03`) and T-I2-05 (`ta-worktrees/T-I2-05`,
  `task/T-I2-05`), both from `7f09b87`. Heavy jobs serialised with `flock ta-worktrees/heavy.lock`; common worker
  rules in `ta-worktrees/WORKER-RULES.md` (outside the repo).
- Next: verify and merge 03 and 05 (second merge needs a rebase of `deploy/compose.yaml`), then 04 + 02, 06 + 08, 07.
- Usage at resume: 5-hour 8 % (resets 10:20 UTC), weekly all 13 %.

## STOPPED FOR REBOOT 2026-11-16 21:52 UTC (latest)

- Nothing is running: no workers, no containers, no builds. Volumes kept. Resume only on the owner's word.
- `integration/i2` = merge of PR #10 (`10f67e2`) plus this state commit; `main` = `62f41ae` untouched.
- T-I2-01 ACCEPTED (Sonnet worker, 67 min, ~263k tokens). Lead re-ran from `make clean`: secrets, set-password
  (scripted), `make up` (8 containers healthy, page 200, candles returned), `make compose-check`, `make infra-check`
  (23 PASS, 0 FAIL, 1 SKIP: Kafka UI check needs `make admin-tools-up`; the worker reports 26 PASS with it),
  `make audit`: all exit 0. `git status` after `make secrets` empty. CI of PR #10 green (5 min 34 s) before the merge.
  `make compose-check` after the merge: ok. Not checked by the lead: chart in a browser, Kafka UI login, lint/test
  (CI covers lint/test).
- Tasks 02..11 pending. No worker was started after 21:48 UTC: too little time before the reboot stop.
- Next after resume: pairs 03 + 05, then 04 + 02, then 06 + 08, then 07 (Sonnet workers, worktrees under
  `/home/roman/Documents/projects/trading/ta-worktrees/`). Worktree `T-I2-01` can be removed.

## Notes for later tasks (from T-I2-01)

- For T-I2-11 hardening / a change request: Kafka `super.users=User:admin;User:ANONYMOUS` (ANONYMOUS = the plaintext
  broker and controller listeners bound to 127.0.0.1 inside the container); `docs/design.md` says `admin` is the only
  super user. Decide: SASL on those listeners or a documented exception.
- CR-T-I2-01-1 (open): Redis key prefix of the `gateway` ACL user is unspecified; provisional `session:*`
  (`SESSION_KEY_PATTERN` in `deploy/redis/start.sh`). T-I2-07 must use `session:<sha256>` or change the constant.
- T-I2-02 must update `tools/compose-check/compose_check/table.py` when services join the `observability` network.
- T-I2-09: `make integration`, the `acceptance` Compose service and `services/*/dev/integration.sh` still use
  unauthenticated Kafka. `tools/dev/lint.sh` and `tools/dev/test.sh` do not run `tools/secrets` and
  `tools/compose-check` tests yet.
- Kafka `admin` SCRAM credential is written when the data dir is formatted: changing it needs `make clean`. An
  iteration 1 Kafka volume must be removed with `make clean`.
- Limits now: strategy-execution 384 MiB, gateway 192 MiB. kafka-ui (profile) 301 / 320 MiB: close to the limit.
- Resources: load average reached ~5-6 during the worker's and the lead's `make up` builds on 4 cores (above the
  target of 3). After resume: one image-building job at a time.
- Usage at stop: 5-hour 37 %+ (resets 01:30 UTC), weekly all 11 %.
