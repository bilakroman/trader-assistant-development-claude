# Iteration 5: summary

Package 1.3.0 (documentation commit c287d39). Branch `integration/i5` (the three debts and the two additions T-I5-05 and T-I5-06, all merged by pull requests 71, 72, 78, 79, 80; the records of the lead come from `records/i5`). Lead: Claude Sonnet 5.5.
2026-12-05. Status: accepted by the owner (2026-12-05); the records and the code of `integration/i5` are merged into `main` by a pull request.

No service behaviour, contract or permanent container changed. No acceptance set and no system set ran (D-080 item 4; owner decision of 2026-12-05): the evidence is the
checks of the tools and of the images (`docs/acceptance-i5.md`).

## Results by debt

### TD-3 (T-I5-01, PR 72): one Dockerfile per service, targets `dev` and `prod`

| Requirement | Result |
| --- | --- |
| Six `Dockerfile` with `base`, `dev`, `prod` (last); `services/*/dev/Dockerfile` removed; `tools/dev/Dockerfile` kept | done; AC-I5-01 passed (worker, verifier, lead) |
| Image names unchanged; Compose `target: prod`; Makefile `--target dev`; `RUN_DEV` condition | done; AC-I5-02 passed; `make ci-image-names` equals `main` |
| Layer order, shared stage cached (`install-php-extensions` once; `composer install`, `go mod download`, `npm ci`, `pip install` cached after a source change) | AC-I5-03 and NC-I5-01 passed on all six (verifier: three services) |
| CI builds `dev` only; re-run of an unchanged commit downloads nothing | AC-I5-04 passed: run 47538260714, attempts 1 and 2; `ci.yaml` did not change in this PR |
| Images equal to the baseline of `main` | AC-I5-05 passed (see differences) |
| READMEs, `integration-*.sh` scripts | done |

Stages: PHP `base` (frankenphp image + extensions), `composer`, `dev`, `vendor`, `prod`; `market-data` `base` (Go image, `go mod download`), `golangci-lint`, `dev`, `build`, `prod`;
`strategy-execution` `base` (Python image, env, venv), `dev`, `prod`; `gateway` `base`, `npm`, `dev`, `build`, `prod`; `web` `base`, `dev`, `build`, `prod`.
Build times are in `reports/i5-resources.md` and `reports/T-I5-01.md`.

AC-I5-13 (integrated head, `/tmp/ta-i5/T-I5-04/ac13.log`): `docker compose build` of the six, the build of each `dev` image through the Makefile, `make ci-image-names` (14 names), all exit 0. Comparison with the baseline:
`dev` config identical for the six; `prod` config identical except the Compose labels (`com.docker.compose.*`, added by `docker compose build`; the baseline was built with `docker build`) and, for `strategy-execution`, the order of two
environment variables; file lists identical for gateway, web, strategy-execution; `market-data` `dev`: four Go telemetry counter names carry the build date and one test-data file name differs by a space (list format), nothing else;
PHP services `prod` identical, `dev` six paths each (apk database, `libcrypto`, `libssl`, `libzstd`: newer Alpine packages of a fresh build); dev tool versions identical (PHP 8.4.27, Composer 2.8.12, the 87 packages of each PHP service,
the same `php -m`). `make elements-plan BASE=origin/main` lists the three debts' elements (tools, Makefile, services, deploy, CI, acceptance code, documentation) and nothing unexpected.

### TD-4 (T-I5-02, PR 71): load collector and monitor

| Requirement | Result |
| --- | --- |
| Collector: one process, CSV every 15 s, columns, start/stop/status, second start says so | done; AC-I5-06 passed (verifier: 5 rows in 62 s, 15 s apart) |
| Files outside git, `LOAD_MONITOR_DIR` (default `~/.claude/dev-monitoring/`), `load-<date>-<tag>.csv`, `cleanup-request.txt`, no deletion | done; AC-I5-07 passed |
| Monitor `make load-wait-critical`: codes 0, 1, 3, 4, variables, one start line | done; AC-I5-08 and NC-I5-02 passed |
| Agents' load in the message, fallback | done; AC-I5-09 passed; the monitor listing itself was found by the verifier and fixed (869b06d) |
| Tests in `make test-tools`, README | done (51 tests); `tools/dev/lint.sh`, `test.sh` list the tool (CR-T-I5-00-1) |

Names of the targets: `load-collector-start`, `load-collector-stop`, `load-collector-status`, `load-wait-critical`. Defaults: `LOAD_MEM_FULL_PERCENT` 2, `LOAD_MONITOR_DIR` `~/.claude/dev-monitoring`, `LOAD_TAG` `i5`,
`LOAD_AGENT_ROOTS` the repository and `<repo>-worktrees`. `make` returns 2 for any failing recipe; the real code (3, 4, 1) is in the `Error N` line and the message. Attribution of the agents' load uses the working directory of a
process and the Compose labels of a container; it cannot tell recent CPU (`ps` gives a lifetime average) and cannot see other users' processes or unlabelled containers: then the message says the choice is by complexity and duration.

### TD-5 (T-I5-03, PR 78): boundaries by service, list of project elements, CI and selection

| Requirement | Result |
| --- | --- |
| `make boundaries-<service>` x6, `boundaries` runs them, unknown name exit 2 | done; AC-I5-10 passed (the forbidden import fails its own service only) |
| One list `tools/elements/elements.toml`, reader `plan_elements`, `make elements-plan BASE=<ref>` | done; AC-I5-11 and NC-I5-03 passed (47 tests, 2 skipped: no git in the `dev-tools` image) |
| `select.py` and `make acceptance*` read the list; `selection.yaml` | removed (vocabulary in `elements.toml [vocabulary]`); `make acceptance-selftest` 46 passed; `CATALOG.md` has the AC-I5 rows (CR-T-I5-03-1) |
| CI reads the list; docs-only green with the D-064 line; pushes warm every image and run no check; audit unchanged; no retry | done; AC-I5-12 passed (scratch pull requests below), NC-I5-04 passed |
| Entries not fixed by the sources | table in `reports/T-I5-03.md` (from `plans/T-I5-03-1.md`) |

Scratch pull requests (closed, not merged, branches `scratch/T-I5-03-*` kept): see `reports/i5-resources.md`.

## Additions decided by the owner during the iteration

Two causes of lost time and CI load were found while the iteration ran. The owner decided to fix them in this iteration (2026-12-05); both are small tools with rules written next to their description,
so that the documentation repository can build on them and copy the rules into `AGENTS.md`.

### T-I5-05 (PR 79): `tools/wait`, the waiting tool `wait-for`

Why: two agents lost about an hour each to waits that could not end (an invalid field of `gh run view --json`, and `pgrep -f` that matched the loop's own command line), and the lead did not know the state of its own pushes.
Classes of failure it removes: a condition that can never become true; an error of the query looking like "not yet"; a process found by a pattern that the waiting command itself contains; leftovers of an agent that has reported;
a time limit standing in for "no progress".

| Subcommand | Waits for | Progress signature (what "moves") |
| --- | --- | --- |
| `pid <N>` | the process ends (a pid that does not exist at the start is an `error`) | CPU time and I/O of its process tree, growth of `--log FILE` |
| `file <path>` | the file exists | the file's state |
| `ci-run <run-id> [--attempt N]` | the run (or the attempt) completes; `done` only for conclusion `success` | status, jobs and steps of the run (through `gh api`) |
| `container <name>` | the container exits | CPU and I/O of the container |
| `probe [--progress-from-output] -- <argv>` | the command exits 0; exit 10 = "not yet", any other code is an `error` | the standard output of the probe |
| `sweep <dir> [--kill]` | nothing to wait for: lists (and with `--kill` ends, by pid) the processes whose working directory is under `<dir>`, never the tool or its ancestors | - |

Result: one start line, then one line `wait-for: RESULT=<done|failed|error|stuck|timeout|leftovers> code=<n> ...` and a diagnosis. Codes: 0 done, 10 the event happened and failed, 1 error, 5 no progress, 3 the safety time passed, 6 leftovers (`sweep`).
`make` shows any non-zero as `Error N` with its own exit 2: the result line is authoritative. "Stuck" is judged by the progress signature, not by the duration of the work: no change for `max(WAIT_STUCK_MIN_S, WAIT_STUCK_FACTOR x the longest gap seen)`
(defaults 300 s and 5; `ci-run` 900 s); a wait whose signature keeps changing never ends as stuck; `WAIT_MAX_S` (7200 s) is only the last resort. No shell strings, no `eval`, no process search by command-line text. Targets: `make wait-for WAIT="<subcommand ...>"`
and `make wait-sweep DIR=<dir> [KILL=1]`. 77 tests; verified by a separate agent (T-I5-05-V).

Files: `tools/wait/README.md` (the description) and **`tools/wait/AGENT-RULES.md`** (rules W-1 .. W-9 for agents and the lead, next to it): no home-made waits (`until`/`sleep` loops, `pgrep -f`, `pkill -f`, `( cmd ) &`); check the query before a long wait;
run the wait as it is (no outer `timeout`, no pipe); read the result line; one wait, one notice; a worker ends its own background commands and sweeps before its report; the lead sweeps after every report; no push to `integration/**` while its push run runs; scale
the variables only in tests. Used in this iteration: the lead's waits after the merges of PR 79 and PR 80, `sweep` of eleven finished agents' worktrees.
Limit: `sweep` inside a shell pipeline lists the other stages of the pipeline (they share the directory); rule W-3 forbids the pipe.

### T-I5-06 (PR 80): a push warms only the images of the changed elements

Why: 23 push runs on `integration/i5` in one day (17 green, 6 cancelled by the next push, about 52 minutes of runner time), about three needed; most were started by the lead's record commits. A push to `main` or `integration/**` warms the cache of the base branch
(a pull request reads the caches of its own ref and its base: D-069); a documentation-only push or a push of one service does not need all 14 images.

What it does: `tools/elements/elements --push BEFORE AFTER` plans the images of the changed elements from `elements.toml`; a push whose changes need no image builds nothing, ends green and writes `Push changes need no image; warm-up skipped.`;
every image is built only for a new branch (`before` all zeros), an unreachable `before` (forced push), a path the list does not cover (`unmapped path`) and a manual run (`workflow_dispatch`, `gh workflow run ci.yaml --ref <branch>`). A pull request is planned as before;
a push runs no check; the guard step fails when an output of the plan (now also `warmup`) is missing or invalid (NC-I5-04 holds for pushes). Measured: a docs-only push 19 s (no image), a web push 34 s (`dev-web`), a service Dockerfile push 42 s (one image),
against about 200 s for a full warm-up; a new branch and a manual run build all 14 images (313-338 s, a cold cache). 64 tests of the elements; verified by a separate agent (T-I5-06-V).

Files: `tools/elements/README.md` and **`tools/elements/CI-RULES.md`** (next to it): how the push planning works and the rules for agents and the lead: a push to `main` or `integration/**` starts a run, so working records (state, plans, reports) go to a branch that
does not match `integration/**` (this iteration: `records/i5`) and reach the base branch with the code or at the end; never push to a base branch while its push run is running (wait with `wait-for ci-run`); do not push a base branch twice with the first run unread;
a full warm-up by hand when the cache report shows eviction.

## CI failures and manual re-runs (D-069)

No CI failure of code. Runs cancelled by concurrency: 47530973893 (PR 71, the worker pushed a fix) and, on `integration/i5`, six push runs of the day, among them 47555921094 (5f5ccb5): the lead pushed f28fdba 31 seconds later and had not waited for the run (finding 17; fixed by T-I5-05/06 and by `records/i5`). One manual re-run of an unchanged commit prescribed by AC-I5-04 / AC-I4-17 (47538260714 attempt 2, green); one more on the
scratch pull request (a) (47549548660 attempt 2, green). The intended failure of NC-I5-04 (47549563808). No automatic retry was added.

## Change requests

| CR | Subject | Resolution |
| --- | --- | --- |
| CR-T-I5-00-1 | `tools/dev/lint.sh`, `test.sh` outside the allowed paths of T-I5-02 and T-I5-03 | owner, 2026-12-05: option 1 (paths added; the same decision named the two `integration-*.sh` scripts and `RUN_DEV` in T-I5-01) |
| CR-T-I5-03-1 | `tests/acceptance/CATALOG.md` has no rows for AC-I5 / NC-I5 (package 1.3.0) | owner, 2026-12-05: option 1 (T-I5-03 adds the rows) |

## Findings for the documentation repository

`reports/i5-findings.md` (18 cases): paths missing from tasks, the catalog rows missing from the package, the exit code of `make`, the provenance attestation that changes the image id, the "clean builder" wording,
loops that waited on an invalid field or on their own command line (about one and a half hours of workers' time in total), the cold cache of scratch pull requests, the audit images built on every code change.

## Deviations and substitutions

`reports/T-I5-04.md` (integration, AC-I5-13) and its logs `reports/T-I5-04-logs/`. Collected from the reports: `check-boundaries` knows `composer.json` as a service marker (needed by the PHP services); `contracts/**` and `deploy/**` before `documentation` in the list; the mypy override for
`plan_elements` in `tests/acceptance/pyproject.toml`; `--no-cache` instead of `docker builder prune` for "a clean builder"; image ids compared with `--provenance=false`.

## Open items

- Copy `tools/wait/AGENT-RULES.md` (W-1 .. W-9) into `AGENTS.md` ("Context economy") and `tools/elements/CI-RULES.md` into the CI part of the design; the next briefs reference the rules by number. Decide whether `AGENTS.md` item 6 (`make agent-status`) should call `wait-for sweep` for the agents it has seen report.

- The AC-I5 rows of `CATALOG.md` and the finding list go to the documentation repository with the results.
- Decide whether the acceptance runners should mount `tools/elements` (finding 12) and whether AC-I5-12 should name the warm cache (finding 15).
- Disk: 7.9 GB free after the builds, 8.3 GB after the owner's decision to remove the six `prod` images of the services and two temporary `ta-i5-new/*` images (and the old tag `web:t-i2-08`); the seven `dev` images and the helper images stay.
- The collector was stopped at the acceptance (its file `~/.claude/dev-monitoring/load-2026-12-05-i5.csv` stays, outside git); `make load-wait-critical` ended after 6 hours with code 3 (no critical signal).
