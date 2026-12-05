# Design, iteration 5

Goes to `/docs/design-i5.md` of the development repository, next to `/docs/design.md`, `/docs/design-i3.md` and
`/docs/design-i4.md`, which stay as they are. Protected.

Iteration 5 starts from the code of iteration 4 on `main` of the development repository. Everything in the earlier
design files that this file does not change still holds. Where they differ, this file wins (for example, the
toolchain Dockerfile of a service is no longer `services/<service>/dev/Dockerfile`).

The owner's decisions behind this iteration are D-079 .. D-088 of the documentation repository; the work items
are TD-3, TD-4 and TD-5 of the technical debt list (`plan.md`), reproduced below with everything a worker needs.
No contract changes (set 1.3.0), no change of service behaviour, no new container in the permanent stack.

## What changes, in one table

| Area | Change |
| --- | --- |
| Images | One `Dockerfile` per service with a shared `base` stage and the targets `dev` and `prod` (TD-3, D-080) |
| Host load | A collector writes load and memory to a CSV file; `make load-wait-critical` ends once when the load rule breaks (TD-4, D-082) |
| Checks | `make boundaries-<service>`; one list of project elements; CI and the acceptance selection read it (TD-5, D-083) |
| Agent rules | `AGENTS.md` carries D-075 .. D-084 and the rules for briefs; the lead plans before it delegates |

## Planning duty of the lead (T-I5-00)

The lead does this itself, before any worker starts. The goal is that every worker gets exactly the context its
part needs and nothing more, and that the order of work is decided on facts of the code, not on this package's
hints.

1. **Collect.** Read the three task files, the debt text they quote, the decisions they cite (D-079 .. D-086), and
   the current state of the code the debt concerns (`Makefile`, `deploy/compose.yaml`,
   `services/*/Dockerfile`, `services/*/dev/`, `.github/workflows/ci.yaml`, `tests/acceptance/selection.yaml`,
   `tests/acceptance/select.py`, `tools/check-boundaries/`, `tools/usage-limit/` as the model for TD-4). Note facts
   that differ from what the task says; a difference that changes the requirement is a change request.
2. **Plan each debt** in `plans/lead-i5.md`, one section per debt: the requirements in a numbered list with their
   source (task file section, decision id); the current state, in the lead's own short facts (file, line or
   target name, what it does today); the target state; the split into briefs; the verification plan with the
   heavy jobs marked; the risks and how a worker would notice them.
3. **Decide the order.** One table in the same file: each brief, what it depends on, which briefs may run in
   parallel with it, the files it may change (its write set), the heavy jobs it starts. Parallel briefs must have
   write sets that do not overlap. The constraints below are inputs, not the answer: the lead confirms each one
   against the code or records why it does not hold.
4. **Write one brief per worker** into `plans/briefs/<task-id>-<n>.md`, in the form of `AGENTS.md` ("Briefs for
   workers"), and one brief per verifying agent (the commands the verifier repeats, nothing else).
5. **Check the plan** against this list before starting any worker:
   - every requirement of the three debts maps to a brief or to a recorded decision not to do it (a
     traceability table in `plans/lead-i5.md`);
   - no two parallel briefs share a path in their write sets;
   - every brief is complete (a worker could do its part from the brief and the sections it names, without
     guessing) and the work of each brief fits in one agent's context; if it does not, the work is split along a
     natural border, the information is not shortened;
   - every heavy job has a log path and a place in the sequence (one heavy job at a time, D-082);
   - the acceptance runs are the ones of "Which checks run when" below, with the reason for each omission;
   - the plan names who reviews the substance of each result.
6. **Start.** There is no message about the plan: the owner reads `plans/lead-i5.md`; later messages follow the
   milestones of `AGENTS.md` ("Context economy", item 4).

The lead keeps the state in `i5-build-state.md` and starts a fresh session after the plan is ready, from the
state file, the plan and the briefs (D-053 rule 1).

### Decomposition hints (not binding)

The lead may split differently when the code says so.

| Debt | A likely split |
| --- | --- |
| TD-3 | (a) the two PHP services, which share one pattern and are the hardest (two multi-stage Dockerfiles, `install-php-extensions`, Composer); (b) the other four services, simple; (c) the wiring: `Makefile` image targets, `deploy/compose.yaml` `target: prod`, the `ci-image-*` build, the toolchain sections of the service READMEs. (c) needs (a) and (b) to verify, so it follows them or is done by the same worker |
| TD-4 | (a) the collector with its start and stop targets; (b) the monitor with its exit codes and its message; (c) the text of the rules for the agents' documentation (the package already carries them in `AGENTS.md`; the worker only checks that `tools/load-monitor/README.md` agrees). (a) and (b) share the CSV format, which is fixed here below |
| TD-5 | (a) `make boundaries-<service>`; (b) the list of project elements and its reader, with its tests; (c) the acceptance selection reading the list (replaces the path rules of `selection.yaml`); (d) the CI steps reading the list. (b) before (c) and (d); (d) after TD-3's CI wiring |

## Constraints on the order of work

| # | Constraint | Why |
| --- | --- | --- |
| 1 | T-I5-00 first, by the lead alone | Everything below is decided there |
| 2 | `Makefile` is changed by all three debts; `.github/workflows/ci.yaml` by TD-3 (target of the image build) and TD-5 (selection of steps); `deploy/compose.yaml`, `services/*/Dockerfile` and `services/*/dev/Dockerfile` only by TD-3; `tests/acceptance/**` only by TD-5; new directories `tools/load-monitor/` (TD-4) and `tools/elements/` (TD-5) by one debt each | Two parallel briefs must not share a file; pull requests that touch the `Makefile` are merged one at a time, the next worker rebases |
| 3 | The CI part of TD-5 follows the CI wiring of TD-3 | Both edit how CI builds images; TD-5's step list is written against the `--target dev` build |
| 4 | The selection part of TD-5 (replacing `selection.yaml` rules) is merged after the acceptance runs of TD-3 | It changes what `make acceptance` selects for later tasks (for example the `Makefile` stops selecting all sets, D-083 item 6) |
| 5 | TD-4 depends on nothing and nothing depends on it | If it goes first, the collector records the load of the rest of the iteration; the data is used in the report |
| 6 | Image builds and other heavy runs go one at a time | D-082 item 5: no parallel image builds while the memory cost is unknown (TD-7); until the monitor exists, the load rule of D-082 is kept by the lead without it |
| 7 | Writing the tests of the new tools (`tools/load-monitor/tests`, `tools/elements/tests`) is done by the worker of the tool; the verifying agent did not write it | D-053 item 5 |

## TD-3: one Dockerfile per service, targets `dev` and `prod`

Requirements (source: TD-3 of `plan.md`, D-080 item 1, D-080 item 4):

1. Each of the six services (`market-data`, `strategy-execution`, `strategy-management`, `strategy-outcomes`,
   `gateway`, `web`) has **one** `services/<service>/Dockerfile` with a shared stage `base` that holds the version
   of the base image and the extensions or system packages both targets need, and the targets `dev` and `prod`.
   `services/<service>/dev/Dockerfile` is removed; the other files of `services/<service>/dev/` (scripts) stay.
   `tools/dev/Dockerfile` (the toolchain of `tools`) is not a service and stays where it is.
2. **Image names do not change** (AC-I4-02): the runtime images keep `trader-assistant/<service>:local`, the
   toolchain images keep `trader-assistant-dev-<unit>:local`.
3. `deploy/compose.yaml` builds the target `prod` (`build.target: prod` on each of the six services); the
   `Makefile` builds the target `dev` for the toolchain images (`-f services/<service>/Dockerfile --target dev`,
   context `services/<service>/`). A build without `--target` gives `prod`: `prod` is the last stage.
4. **Layer order is kept**: the dependency manifests are copied and the dependencies installed before the source
   is copied, in both targets. A change of one source file must leave the dependency layers cached.
5. The shared stage is built once for both targets on the same builder: after `dev` has been built, `prod` of the
   same service reports the shared layers as cached (for the PHP services this is the point: `install-php-extensions`
   is compiled once, it was the step that failed CI on 2026-11-27).
6. **CI builds only `dev`** (the toolchain images), as now; CI does not build or start a `prod` image, and
   nothing in the workflow or the `Makefile` targets it uses names `prod` (D-080 item 4). `make compose-check`
   renders the configuration and builds nothing.
7. How dependencies are stored in the image build (BuildKit cache mounts or a named volume) is **not** decided
   here: it waits for the measurements of TD-7. Keep the present way (layers).
8. Docs: the "Toolchain convention" section of each service README names the new place of the Dockerfile and the
   target; nothing else in the READMEs changes.

Facts the worker needs (verified against `main` of iteration 4; the lead re-checks them in T-I5-00):

| Service | Prod Dockerfile today | Dev Dockerfile today | What they share |
| --- | --- | --- | --- |
| `strategy-management`, `strategy-outcomes` (PHP) | `dunglas/frankenphp:1.13.5-php8.4-alpine` stage `base` with `install-php-extensions amqp-2.1.2 rdkafka-6.0.5 pdo_pgsql apcu-5.1.28 pcntl`; stage `vendor` (`composer install --no-dev ...`); final stage with `adduser`, `setcap -r`, config, code | the same image and the same extensions line, Composer, `composer install` with dev dependencies into `/opt/app`, `WORKDIR /work` | base image, extensions |
| `market-data` (Go) | `golang:1.26.11-bookworm` build stage, `go mod download`, `go build`, final `alpine:3.21.3` | `golang:1.26.11-bookworm` plus `golangci-lint v2.15.0` (copied from its image), module cache, race-built standard library and Kafka client | Go image, `go.mod` and `go mod download` |
| `strategy-execution` (Python) | `python:3.12.16-slim`, venv, `pip install --require-hashes -r requirements.txt` | the same image, `requirements-dev.txt` | Python image, venv |
| `gateway`, `web` (Node) | `node:22.23.5-bookworm-slim` build stage with `npm ci`, then a runtime stage (`node` for gateway, `nginx-unprivileged` for web) | `node:22.23.5-bookworm-slim`, `npm ci` into `/node_modules` | Node image |

Allowed to change for TD-3: `services/*/Dockerfile`, `services/*/dev/Dockerfile` (removal), the toolchain sections
of `services/*/README.md`, `Makefile` (image build rules `IMAGE_DOCKERFILE`, `IMAGE_BUILD_ARGS`, `ci-image-*` and
what they need), `deploy/compose.yaml` (only `build.target: prod`), `.github/workflows/ci.yaml` (only if the
build step needs it), scripts under `services/*/dev/` that name the old Dockerfile path. `deploy/**` is a global
setting (D-083 item 6): the owner's approval of this package is the agreement for exactly this change.

## TD-4: load collector and monitor

Requirements (source: TD-4 of `plan.md`, D-082):

1. **Rule (D-082).** The load average over one minute is at most 5. A value above 5 is allowed up to 10
   minutes in a row; above 7, up to 5 minutes in a row. Memory is a limit: critical when it is fully used for
   more than 5 minutes in a row. Peaks and averages are data for analysis, not deviations from a target.
2. **Collector.** One permanently running process. Every 10 to 15 seconds it appends a row to a CSV file. Columns:
   `time` (UTC, ISO 8601), `load1`, `mem_available_kib`, `mem_total_kib`, `swap_used_kib` (from `/proc/loadavg`
   and `/proc/meminfo`). It is started and stopped by make targets (`make load-collector-start`,
   `make load-collector-stop`, `make load-collector-status`; names may be adjusted, the report lists them). A second
   start while one runs does nothing and says so. It is started by the lead or the owner in the user session; it is
   **not installed as a system service** (`AGENTS.md`, rule 10: no change of the host system). Standard library
   only.
3. **Files.** Outside git, in the directory of the current development monitoring: `LOAD_MONITOR_DIR`, default
   `~/.claude/dev-monitoring/` (next to the usage file of `tools/usage-limit`; owner decision D-086). A new
   file is created when an iteration starts (the file name carries the iteration tag, `LOAD_TAG`, for example
   `i5`) and at a start after a stop on a new day: `load-<date>-<tag>.csv`. At start, if files older than one
   month exist, the collector writes `cleanup-request.txt` in the directory (the names and ages) and prints the
   request; `make load-collector-status` shows it. It never deletes anything; the lead tells the owner, who decides
   (nothing is deleted without asking). Other similar monitoring files may be put in the same directory.
4. **Monitor.** `make load-wait-critical` is a background command of the lead, built like `usage-wait-stop`
   (D-072, D-074): it reads the CSV every 15 seconds, prints almost nothing while waiting, carries its own timeout,
   and ends **once** with the result; the agent does not read the CSV itself. Exit codes:

   | Code | Meaning |
   | --- | --- |
   | 0 | Critical: load above 5 for more than 10 minutes in a row, or above 7 for more than 5 minutes in a row, or memory fully used for more than 5 minutes in a row. The message names the rule, the observed duration and maximum, and the heaviest agent processes and containers (item 5) |
   | 1 | Error (no collector file, unreadable file, bad setting) |
   | 3 | Six hours without a critical signal: start it again |
   | 4 | The collector has stopped: the newest row is older than four sampling intervals (60 seconds by default). The message says how to start it |

   "Memory fully used" means `mem_available_kib` at or below `LOAD_MEM_FULL_PERCENT` percent of `mem_total_kib`
   (default 2: the kernel never reports exactly zero, so "fully used" is a share, owner decision D-086; the value is a first estimate and is refined from the collector's data). Every threshold and duration
   has an environment variable (`LOAD_WARN`, `LOAD_WARN_S`, `LOAD_HIGH`, `LOAD_HIGH_S`, `LOAD_MEM_S`,
   `LOAD_SAMPLE_S`) so that tests run in seconds.
5. **Who is heavy.** The message lists only what the agents started, not every process of the system: the five
   heaviest processes by CPU and the five heaviest containers by CPU. A process is the agents' when its working
   directory is under one of `LOAD_AGENT_ROOTS` (default: the repository and the worktree directory beside it); a
   container is the agents' when its Compose project name starts with `ta-` or equals the working project, or its
   working-directory label is under those roots, whichever is available. When they cannot be told apart, the
   message says so, and the lead chooses whom to pause by the complexity and duration of the agents' tasks
   (D-082 item 1).
6. **Rules for agents** (already in this package's `AGENTS.md`, "Host load"): an agent reacts only to the critical
   signal of the monitor; the lead decides whom to pause; reports give peaks and averages as data. Until the
   collector and the monitor exist, the rules that need them do not apply and their absence stops nothing.
7. Unit tests on synthetic CSV files, with the durations scaled by the environment variables; they run in
   `make test-tools`. Code and tests live in `tools/load-monitor/`, with a `README.md` of the commands, the
   columns, the codes and the variables.

Allowed to change for TD-4: `tools/load-monitor/**` (new), `Makefile` (the new targets and `.PHONY`),
`tools/requirements-dev.in`/`.txt` only if a test dependency is unavoidable (not expected), `tools/README.md` (one
line). Not allowed: `services/**`, `deploy/**`, `tests/acceptance/**`, `.github/**`.

## TD-5: checks by service, the list of project elements

Requirements (source: TD-5 of `plan.md`, D-083, D-064, D-069, D-076):

1. **`make boundaries-<service>`** checks one service (`python -m boundaries services/<service>`, the checker
   already takes a path). `make boundaries` stays and runs the per-service targets one after another (same result
   as today). An unknown service name is an error with exit code 2 and the list of services. Once the target
   exists, the agents' rule of D-083 item 3 applies: the agent runs `make boundaries-<service>`, and the general
   target is run nowhere by agents.
2. **One list of project elements** (a file with paths and checks; the format needs no package beyond the
   standard library of Python 3.12, so the CI runner, the toolchain image and the acceptance image can all read
   it; TOML is the suggestion). For every element or group: the paths it covers, and which checks it needs:
   `lint`, `test`, `boundaries` (per unit), the toolchain **image** that those checks need, the **acceptance
   sets**, `contracts`, `compose-check`. There is no second list: CI and the acceptance selection both read this
   one, and `tests/acceptance/selection.yaml` stops holding path rules (it may keep the vocabulary of the sets, or
   disappear; the worker decides and the report says which).
3. **A reader** (a small Python program in `tools/elements/`, standard library only) answers: for a list of
   changed paths (`git diff --name-only <base>...HEAD`, uncommitted and untracked files in a working copy), which
   elements they belong to, which checks, which images, which sets, with the reason of each. `make elements-plan
   BASE=<ref>` prints that and runs nothing. A path takes the **first** element whose patterns match, as in
   `selection.yaml` today; the order of the list is the precedence and is stated in the file's header.
4. **Initial content** (from TD-5, D-064, D-076, D-083 and the present `selection.yaml`; entries that these do not
   fix are the worker's and the lead's call, each recorded in the report):

   | Element | Paths | Checks |
   | --- | --- | --- |
   | documentation | `*.md` anywhere, `docs/`, `reports/`, `plans/`, `change-requests/`, `tasks/` | none (D-064) |
   | service `<s>` | `services/<s>/**` | `lint-<s>`, `test-<s>`, `boundaries-<s>`, image `dev-<s>`, `compose-check`, acceptance set `<s>` |
   | `tools` used by a set | `tools/secrets/**`, `tools/stack/**`, `tools/compose-check/**`, `tools/measure/**`, `tools/contracts/**`, `tools/infra-check/**` | `lint-tools`, `test-tools`, image `dev-tools` and the tool's own image, every acceptance set |
   | other `tools` | the rest of `tools/**` | `lint-tools`, `test-tools`, image `dev-tools`; no acceptance set |
   | contracts | `contracts/**` | the checks of every unit, `contracts`, every acceptance set (D-083 item 6) |
   | deploy | `deploy/**` | the checks of every unit, `compose-check`, every acceptance set (D-083 item 6) |
   | Makefile | `Makefile` | none required (D-083 item 6; its targets are checked in the work on them) |
   | acceptance code | `tests/acceptance/**` except `sets/<set>/**` | its own checks only: the acceptance self-test and the lint of the acceptance code (D-076); no set |
   | checks of a set | `tests/acceptance/sets/<set>/**` | that set |
   | fixtures | `tests/fixtures/**` | every acceptance set |
   | CI | `.github/**` | every unit's checks and every image (the workflow validates itself); no acceptance set |
   | unknown | any other path | every unit's checks, every image, every acceptance set (fail safe, reason `unmapped path`) |

   Changes against today: `Makefile` no longer selects every acceptance set, and the shared acceptance code
   selects no set (both are D-083 item 6). Everything else keeps today's result.
5. **CI reads the list.** On a pull request a step plans the checks from the changed paths, then builds only the
   images those checks need, runs only those checks, and skips the rest; a change of documentation only still
   ends green with every code step skipped (D-064, with the same summary line). On a push to `main` or
   `integration/**` CI still builds every toolchain image to warm the cache (D-069) and runs no check, as now. The
   dependency audit keeps its present rule (it runs whenever CI runs code checks; reported, not blocking, D-064).
   `make ci-image-names` stays the full list. There is no automatic retry anywhere (D-069).
6. **The acceptance selection reads the list.** `select.py` and `make acceptance`, `make acceptance-plan`,
   `make acceptance-selftest` keep their commands and their output form; the table of example changes of
   AC-I4-04 is updated to the new content (item 4) and gains the examples of AC-I5-09. `CATALOG.md` and its
   self-check (AC-I4-06) are unchanged and still pass.
7. Tests of the reader on a table of example changes, in `tools/elements/tests` (run by `make test-tools`).

Allowed to change for TD-5: `tools/elements/**` (new), `tools/check-boundaries/**` (only if per-service use needs
it, not expected), `Makefile` (`boundaries-*`, `elements-plan`, what CI and the selection call),
`.github/workflows/ci.yaml`, `tests/acceptance/selection.yaml`, `tests/acceptance/select.py`,
`tests/acceptance/selftest/**`, `tests/acceptance/Dockerfile` (only to make the reader reachable). The path
`tests/acceptance/**` is protected by default (`AGENTS.md`, rule 2); T-I5-03 lists exactly these files. Not
allowed: the checks in `tests/acceptance/sets/**`, the stubs, the oracle, `services/**`, `deploy/**`.

## Which checks run when (this iteration)

| Moment | What runs | Who |
| --- | --- | --- |
| A worker changes a service's Dockerfile (TD-3) | `make lint-<service>`, `make test-<service>`, `make boundaries-<service>` once it exists (else `make boundaries`); the builds of both targets and the image comparison of AC-I5-05; **no acceptance set** | worker; the verifying agent repeats them |
| A worker changes `tools` (TD-4, TD-5) | `make lint-tools`, `make test-tools`; for the acceptance code of TD-5 also `make acceptance-selftest`; **no acceptance set** (D-083 item 6: `Makefile` and tools have only their own checks) | worker; the verifying agent repeats them |
| A task changes `.github/workflows/ci.yaml` | The pull request's CI, and the scratch pull requests of the task's verification | worker, lead |
| Integration (T-I5-04) | The builds and the image comparison of AC-I5-13 on the integrated code; no `make lint`, `make test`, `make audit`, general `make compose-check`, `make contracts` (D-083 item 5, D-084 item 2) | lead |
| Iteration gate | No acceptance set of a service, no system set, no `make acceptance-all`, no prod acceptance (D-080 item 4). The iteration changes the tools of work with the code and the build of the images, not the services (owner decision of 2026-12-05): the evidence is the checks of the tools and of the images in `acceptance.md` | lead |

The known intermittent failure of AC-I3-09 (TD-2) does not concern this iteration: no set that contains it is run.

## Resources

No permanent container changes; the memory budget is unchanged (3376 MiB). The iteration reduces the work of CI
and of the agents; the report records, for each pull request of the iteration, the images CI built and the steps it
ran, against what it ran before (all). The collector records the host load for the whole iteration; the lead puts
the peak and the average of each heavy job in `reports/i5-resources.md` as data for analysis (D-082 item 3).
