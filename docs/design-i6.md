# Design, iteration 6

Goes to `/docs/design-i6.md` of the development repository, next to `/docs/design.md`, `/docs/design-i3.md`,
`/docs/design-i4.md` and `/docs/design-i5.md`, which stay as they are. Protected.

Iteration 6 starts from the code of iteration 5 on `main` of the development repository. Everything in the earlier
design files that this file does not change still holds. Where they differ, this file wins.

The owner's decisions behind this iteration are D-079 .. D-084, D-086, D-089 and D-090 of the documentation
repository, and the owner's decision of 2026-12-06 on the composition and the order of the iteration (TD-7, then
TD-6). The work items are TD-7 and TD-6 of the technical debt list (`plan.md`), reproduced below with what a worker
needs. No contract changes (set 1.3.0), no change of service behaviour, no change of the production images, no new
container in the permanent stack.

## What changes, in one table

| Area | Change |
| --- | --- |
| Time of runs | Named blocks with begin and end times in a CSV journal of every run of the acceptance runner, of its checks and of the CI steps; a command that shows durations and shares, compares runs and joins them with the host load of the collector (TD-7, D-081) |
| Dev environment | A permanent Compose project of the developer, started from the working copy of an agent, with commands to apply a change to one service and to clean it (TD-6, D-080, D-083) |
| Dev acceptance | A kind for every row of the catalogue of checks; `compose-check` for one service; the user and secrets checks per service; a run of the acceptance of one service on dev (TD-6, D-080 item 5) |
| Agent rules | `AGENTS.md` carries D-089 and D-090: links to the rules of the tools, the records branch, the findings file, no path lists in tasks |

## Planning duty of the lead (T-I6-00)

The lead does this itself, before any worker starts. The goal is that every worker gets exactly the context its
part needs and nothing more, and that the order of work, the paths and the files are decided on facts of the code,
not on this package's hints (D-090: the package says what is required and what is critical, the lead says where).

0. **Start the iteration's tooling.** Start the load collector (`make load-collector-start`) and the monitor
   (`make load-wait-critical`), create the branch `records/i6` (`tools/elements/CI-RULES.md`), the findings file
   `reports/i6-findings.md` and the push log `reports/i6-pushes.md` on it (D-089).
1. **Collect.** Read the task files, the debt text they quote, the decisions they cite, and the code the debts
   concern: `tests/acceptance/run-set.sh`, `run-sets.sh`, `lint.sh`, `acceptance/bridge.py`, `acceptance/setcatalog.py`,
   `acceptance/selection.py`, `sets/common/`, `sets/*/set.env`, `sets/*/ops.sh`, `CATALOG.md`; `Makefile` (targets
   `acceptance*`, `compose-check`, `clean`, `up`, `secrets`, `lint-*`), `tools/stack/` (`guard.sh`, `clean-test.sh`,
   `test-stack.mk`), `tools/compose-check/`, `tools/load-monitor/`, `tools/wait/`, `tools/elements/` (`elements.toml`),
   `deploy/compose.yaml`, `services/*/Dockerfile`, `.github/workflows/ci.yaml`, `reports/i5-resources.md`. Note facts that
   differ from what the task says; a difference that changes a requirement is a change request.
2. **Plan each debt** in `plans/lead-i6.md`, one section per debt: the requirements in a numbered list with their
   source; the current state in the lead's own short facts; the target state; the split into briefs; the verification
   plan with the heavy jobs marked; the risks and how a worker would notice them.
3. **Decide the order** inside the constraints below: one table, each brief with what it depends on, what runs in
   parallel with it, its write set (the paths and the files, set from the code), its heavy jobs. Parallel briefs
   have write sets that do not overlap. Check that every requirement can be met inside the write sets (D-090): the
   scripts that list the tools get the new tools; every id of `acceptance.md` gets a row in `CATALOG.md`.
4. **Write one brief per worker** into `plans/briefs/<task-id>-<n>.md` (it starts with the link to
   `tools/wait/AGENT-RULES.md`, `AGENTS.md`, "Rules of the tools"), and one brief per verifying agent.
5. **Check the plan** against this list before starting any worker:
   - every requirement of the two debts maps to a brief or to a recorded decision not to do it (traceability table);
   - no two parallel briefs share a path in their write sets;
   - every brief is complete and fits in one agent's context; if it does not, the work is split along a natural
     border, the information is not shortened;
   - every heavy job has a log path and a place in the sequence (one at a time, D-082 item 5);
   - every new id of `acceptance.md` has a responsible brief for its row in `CATALOG.md`;
   - every criterion's "How to check" has been read for actions that need the owner's consent (`docker builder
     prune`, deleting images) and for dependence on the state of the cache (D-089 item 4);
   - the plan names who reviews the substance of each result.
6. **Start.** There is no message about the plan: the owner reads `plans/lead-i6.md`.

The lead keeps the state in `i6-build-state.md` and starts a fresh session after the plan is ready, from the state
file, the plan and the briefs (D-053 rule 1).

### Decomposition hints (not binding)

| Debt | A likely split |
| --- | --- |
| TD-7 | (a) the journal writer and the named blocks of the runner (`run-set.sh`, `run-sets.sh`, the bridge operations); (b) the blocks and the times of the checks inside the acceptance code; (c) the analysis command and the history; (d) the CI steps. (a) before (b) and (c); (d) is independent of (a) and shares only the CSV format, fixed below |
| TD-6 (a) | (1) the project, the ports, the secrets and the volumes, with the guards; (2) the overlay and the apply command for each language group (PHP, Go, Python, Node and web); (3) clean and the description for agents. (1) before (2) and (3) |
| TD-6 (b) | (1) the kinds of checks in the catalogue and the self-check; (2) `compose-check` of one service and the removal of the sum of memory limits from the tool; (3) the user and secrets checks per service; (4) the dev run of one service, which needs the overlay of TD-6 (a) and the blocks of TD-7. (1) .. (3) are independent of each other |

## Constraints on the order of work

| # | Constraint | Why |
| --- | --- | --- |
| 1 | T-I6-00 first, by the lead alone | Everything below is decided there |
| 2 | **All of TD-7 (T-I6-01) is accepted and merged into `integration/i6` before any work of TD-6 starts** | The owner's order. Both debts change the runner and the `Makefile`; TD-6's dev run is built with the named blocks, not retrofitted; the measurements are what D-082 item 5 and the choice of dependency storage wait for |
| 3 | Shared files: the acceptance runner (`run-set.sh`, `run-sets.sh`) by TD-7 and then by TD-6 (b) (4); `Makefile` by every task; `tools/stack/` by TD-6 (a) only; `tools/compose-check/` and `tests/acceptance/CATALOG.md` with its self-check by TD-6 (b) only (and the rows of the new ids by every task that adds ids); `deploy/` and the service Dockerfiles by TD-6 (a) only, and only as constraint 5 says | Two parallel briefs must not share a file; pull requests that touch a shared file are merged one at a time, the next worker rebases |
| 4 | TD-6 (b) (4), the dev run of one service, follows TD-6 (a) (the overlay) | The dev run starts the service from the dev overlay |
| 5 | **`deploy/**` and `contracts/**` are global settings (D-083 item 6).** The existing files of `deploy/` (the production `compose.yaml` and the rest) are not changed in this iteration. The dev overlay is a **new** file; the owner's approval of this package is the agreement to add it. A change of an existing file of `deploy/` that the overlay seems to need (for example a variable for the build target) is a change request to the owner | D-083 item 6; the same way iteration 5 handled `target: prod` |
| 6 | The `prod` result of every service Dockerfile does not change: the stages `base` and `prod` keep their content; a new stage or a script beside it is allowed | D-080 item 4; AC-I6-16 |
| 7 | Image builds and other heavy runs go one at a time | D-082 item 5, until TD-7's measurements are used to decide otherwise (the decision is not made in this iteration) |
| 8 | The tests of a new tool or of a changed runner are written by the worker of that tool; the verifying agent did not write them | D-053 item 5 |

## TD-7: time of runs by named blocks

Requirements (source: TD-7 of `plan.md`, D-081, D-082 items 3 and 5):

1. **Named blocks.** Every run of the acceptance runner (the set of a service, the system set, `make
   acceptance-all`) writes a journal with the begin and the end time of named blocks. The set of names is fixed in
   one place and covers at least: the build of images, the start of the stack, the wait for readiness, a change of
   configuration with re-creation of containers, a restart or a failure made by a scenario, a group of checks,
   the stop and the clean-up. The blocks of the scenario (change of configuration, restart, failure) are named by
   the check or by the bridge operation that makes them, not guessed from outside. Blocks may nest; the analysis
   never counts the same time twice.
2. **Format.** CSV, one file per run, UTC times, the columns `time,run,set,block,event,result` (suggested: `event`
   is `begin`, `end` or `check`; `result` is `ok`, `failed` or `interrupted` for an `end`, `pass`, `fail` or `skip`
   for a `check`). The journal carries the results of the checks too (TD-7: "и результатами проверок").
   Duration and share of a block are computed from the pairs at analysis time, not stored. A `begin` always has
   its `end`: a failure, a timeout, SIGINT and SIGTERM close the open blocks with the result (NC-I6-01).
3. **The existing outputs stay as they are.** `summary.txt` of a run and the table of `make acceptance-all` keep
   their lines and their form (AC-I6-03); the journal is added, nothing is replaced.
4. **Time of each check.** `pytest` runs with `--durations` so that the time of every check of a run is saved with
   the run (AC-I6-02).
5. **CI steps.** The same CSV form for the steps of a CI run (name, begin, end, result), taken from the run data
   of GitHub after the run (AC-I6-06). There is no change of what CI runs.
6. **Analysis.** One command shows, for one run, the blocks with their duration and their share of the whole
   run and the slowest checks; for two or more runs, a comparison. The history of runs is kept for the comparison:
   it survives the next run (the runner removes the run directory at its start, `rm -rf` of
   `tests/acceptance/.runs/<set>`, so the history is stored elsewhere), `make clean-test` and a new branch; it is
   outside git; nothing in it is deleted by a tool (the cleanup is the owner's decision). Where it is kept is the
   lead's choice.
7. **Load and memory per block.** The mean and the peak of the host load and memory in each block are got by
   joining the journal by time with the collector's CSV (`load-<date>-<tag>.csv`, columns `time,load1,
   mem_available_kib,mem_total_kib,swap_used_kib`, UTC, 15 s apart; `tools/load-monitor/README.md`). When the
   collector is not running, the runner writes into the journal a snapshot (`/proc/loadavg`, `MemAvailable`) at the
   boundaries of the blocks; **the absence of the collector never stops a run** (NC-I6-02).
8. **No threshold.** The record is complete enough for analysis; there is no cut-off for which blocks are
   recorded. The analysis does not judge the blocks (no "too slow" verdict): that is for the owner and the lead
   reading it.
9. **What this task does not decide:** whether builds may run in parallel (D-082 item 5) and how dependencies are
   stored in the image build. It produces the data for them; the summary of the iteration reports the data.

Facts the worker needs (from `main` of iteration 5; the lead re-checks them in T-I6-00):

| Where | What it does today |
| --- | --- |
| `tests/acceptance/run-set.sh` | Steps through `step NAME COMMAND...` in the background (variable `STAGE`): remove a leftover project, build images, lint of the acceptance code (skipped under `run-sets.sh`), secrets (and the account), start (`set_prepare`, `up -d`, `wait-ready.sh`), the checks (`pytest` in the acceptance container, the bridge loop in the background), the host-network checks and `set_finish`, the final checks; on every exit: logs, removal of the project, `summary.txt`. `rm -rf "${RUN_DIR}"` at the start. A background function `sample_load` writes `load.log` (load of the host and the memory of the project's containers) every 15 s |
| `run-sets.sh` | Builds and lints the acceptance image, runs the sets one by one, prints and writes the table `durations.txt`; takes the duration of a set from the line `duration:` of its `summary.txt` |
| bridge | A check that needs the host writes a request file; `bridge_loop` runs the operation of `sets/<set>/ops.sh` and writes `.exit` and `.done`; the operations are where configuration changes and restarts of the system set happen |
| Reference measurement | Iteration 2: ten checks with a change of stack state and waits of timers take about 80 % of 4399 s. For iterations 3 to 5 no time by step exists |
| CI | `.github/workflows/ci.yaml` has named steps (plan, build toolchain images, contracts, lint, unit tests, boundaries, compose check, audit, cache report); GitHub gives the begin and the end of every step of a run |

## TD-6: the permanent dev environment and the dev acceptance

Requirements (source: TD-6 of `plan.md`, D-080, D-082, D-083):

### (a) The dev environment

The three environments, and what separates them:

| | Production (`trader-assistant`, called "the working project" in earlier files) | Dev (`ta-dev`, new) | Test (`ta-test`, `ta-test-<set>`) |
| --- | --- | --- | --- |
| Status | The production environment. There is none now and no need to update it (D-080 item 4); nothing in this iteration starts, changes or depends on it | Permanent, the developer's | Temporary, one per run |
| Why it exists | What goes to production | Easier and faster to start and to develop on; more ways to find errors (debug is on); nothing can break production before a change is finished | Automatic checks |
| Images | `prod` | Permanent `dev` images | `prod`; for the dev acceptance of a service, its permanent `dev` image |
| Code | Built into the image | Mounted from the working copy of an agent, one agent per service | Built into the image |
| Started by | The owner, when production exists | Agents; the owner too, to open the application in a browser at a stage of the work | The runner |
| Data | Valuable | May be cleaned | Removed after the run |

1. **A separate permanent project.** A Compose project of the developer with its own name, its own host ports,
   its own secrets and its own volumes. The name matches neither the production project `trader-assistant` nor the
   test pattern `^ta-test(-[a-z0-9]+)*$` (suggested name: `ta-dev`). The ports are the working ports plus an offset
   that differs from the production ports and from the test offset 10000 and keeps every port below 32768, the start
   of the Linux range of outgoing ports (suggested offset: +7500, the owner's choice of 2026-12-06: 8080 becomes 15580 and 15672 becomes 23172; none of the dev ports equals a working or a test port).
   The secrets are in their own directory, not `deploy/secrets` and not the temporary directory of the test
   stacks, and are never committed.
2. **The whole stack or the needed parts, and debug.** One command starts the whole stack or the named services with the
   infrastructure they need, with the development tools and **with debug on** (at least the log level `debug`; a
   language debug tool where the lead finds it cheap; never in the `prod` stage or the production configuration).
   The started stack can be opened in a browser: the command prints the address of the page and the application
   account is set as for any stack (`make set-password` for the dev secrets), so that the owner can look at the whole
   application at a stage of the work. A service is not restarted for each operation. Where the
   chosen parts do not fit in memory (see "Resources" below), the command says so before it starts.
3. **From the working copy of an agent.** A service runs on the code of a working copy chosen per service (a
   variable of the service; the default is the repository root). Two agents with two working copies (git
   worktrees, as under `../ta-worktrees`) can use one dev stack: each works with its own service, and **one
   service has one agent at a time**. Nobody else changes a service's container.
4. **Apply a change.** One command per service applies the change of its code (a hot reload, a restart of that
   container alone, or a rebuild: the lead picks per language). Only that service's container is touched; the
   others keep running. For every service there is a written description, for agents, of what to do to apply
   a change and how long it takes (PHP with FrankenPHP: `strategy-management`, `strategy-outcomes`; Go: `market-data`;
   Python: `strategy-execution`; Node: `gateway`; `web`).
5. **Clean.** One command removes the containers, the volumes and the secrets of the dev project (the data of the
   permanent dev stack may be cleaned). It lists what it removes and removes only with an explicit confirmation
   variable, as `make ci-cache-clean` does with `CONFIRM=1`. It never touches the production project or a test
   project, and `make clean-test` and the test guard never touch the dev project: the test commands refuse the
   dev project, and the dev commands refuse every other project (NC-I6-03).
6. **No change of container limits.** The overlay does not raise or lower any memory or CPU limit of the
   containers table (`docs/design.md`, `docs/design-i3.md`); a service that is run with a dev tool that needs
   more memory is a change request. The sum of the limits of the permanent stack (3376 MiB) is unchanged.
7. **Global settings.** Constraint 5 above: a new overlay file, no change of an existing file of `deploy/`.
8. **Not in this task:** the full acceptance on dev at the gate (D-080 item 5), a run of the system set on dev,
   changes of service behaviour.

### (b) The dev acceptance

9. **A kind of every check.** A kind says what a check is about, so that the dev acceptance runs the right ones.
   The kind belongs to a **test**, not to a row: one id may be split into tests of several sets (AC-I3-09 has five
   tests, in `market-data`, `gateway`, `strategy-execution`, `web` and `system`), and the sets are what the dev run
   selects. Each test carries its kind (a marker in the code); the column `Kind` of
   `tests/acceptance/CATALOG.md` is generated from the markers like the column `Tests`, and written by hand for a
   row that has no test. Kinds of a check of a service or of the stack:
   `behaviour` (what the service does through its interfaces, whichever image it runs from), `prod` (a property of
   the artifact that goes to production: the content of the `prod` image, the deployment as shipped), `dev` (a
   property of the dev environment: the overlay, mounted code, permanent dev images). Kinds of what is not a check
   of a service: `tool` (a check of a tool, of the runner, of CI or of the catalogue itself: the steps of the
   iteration gate and the self-check), `manual` (a check by the owner), `inactive` (a retired or derived row that
   has no test of its own). The dev acceptance of a service runs the tests of its set of the kinds `behaviour`
   and `dev`; the system set is prod acceptance and is not part of it. The self-check (AC-I4-06) fails when a test
   has no kind, a row has no kind, or a kind is not in the list (NC-I6-05). The lead marks the existing tests and
   rows and lists in the summary the tests marked `prod` or `dev` and every one whose kind was not clear, for the
   owner to read.
10. **`compose-check` of one service.** `make compose-check` keeps checking the whole stack and gains a mode for
    one service: the rules of the container (memory and CPU limits, health check, `no-new-privileges`, non-root,
    networks, ports, image names) without the check of the sum of the memory limits; **the check of the sum is
    removed from the tool** (D-080 item 5: the limits of the containers are calculated from the budget, not the
    budget from them). The duty of D-083 item 7 stays with the agent who changes a limit: it checks the total
    by the table of the containers and tells the owner if the budget is exceeded. The mode of one service does
    not fail for a problem of another service (NC-I6-04).
11. **User and secrets checks per service.** The checks of AC-I2-14 that concern a single service, applied to every
    service: its main process runs with a non-zero user id; no secret is in its image or in its environment; the
    Docker socket is not mounted. They run in the acceptance of the service, not only in the system set.
12. **The dev acceptance of one service.** The dev images and the dev environment are **permanent**: each service has
    a runnable dev image that is built once, named, kept, and used by the dev stack and by the acceptance alike (the
    owner's reading of TD-6, 2026-12-06: what is temporary today is the dev image, a one-off container of tools that
    exists for one operation; this iteration makes it permanent). The checks are what runs in a **temporary** place:
    one command runs, for one named service, its acceptance on dev in the temporary project of the set
    (`ta-test-<set>`), which takes the permanent dev image of the service as its base (D-080 item 5) and does not
    build it again: the checks of its set of the kinds `behaviour` and `dev`, the container rules of item 10 for it,
    the checks of item 11. It runs when the work on the service is finished, does not wait for other services, does not run other
    sets, and obeys the host load rule (D-082). Its blocks are recorded as TD-7 says. The checks of the kind `prod`
    do not run in it.
13. **Not the system set.** The system set and `make acceptance-all` stay prod acceptance (D-080 item 3).

Facts the worker needs (from `main` of iteration 5; the lead re-checks them in T-I6-00):

| Where | What it does today |
| --- | --- |
| Dev today | The "dev" of a service is a temporary thing: a toolchain image (`trader-assistant-dev-<unit>:local`, target `dev` of its `Dockerfile`) that runs `lint` and `test` as one-off containers on the mounted code. Services run only from `prod` images through `deploy/compose.yaml`; there is no overlay, no dev project and no mounted code in a running stack |
| Projects | The production project is `trader-assistant` (`name:` of `compose.yaml`, called the working project in earlier files; it does not run now), the test projects `ta-test` (the system set, ports + 10000) and `ta-test-<set>` (service sets). `tools/stack/guard.sh` accepts only the test pattern and refuses the working project and `deploy/secrets`; `tools/stack/clean-test.sh` removes every project that matches the test pattern, found by its Compose label, and the secrets of those projects |
| Ports | Working: web 8080, grafana 3000, prometheus 9090, postgres 5432, redis 6379, kafka admin 9094, kafka ui 8081, rabbitmq ui 15672, gelf 12201/udp; tests add `TEST_PORT_OFFSET` 10000 |
| `compose-check` | `tools/compose-check` renders the configuration twice (default ports and shifted ports) and compares it with the table of containers: limits, ports, names, image names, **and the sum of the memory limits (3376 MiB)** |
| Sets | `tests/acceptance/sets/<set>/set.env` says what to build and start; the common checks of `sets/common/` run in every service set; the catalogue `CATALOG.md` has the columns ID, Set, Tests, Mode, Notes and a self-check (`make acceptance-selftest`) |
| Host | Four cores, 5.9 GiB of memory (`reports/i5-resources.md`): the whole stack (3376 MiB of limits) fits alone, and does not fit beside a second whole stack (for example the system set) |

## Which checks run when (this iteration)

| Moment | What runs | Who |
| --- | --- | --- |
| A worker changes a tool, the runner or the acceptance code | `make lint-tools`, `make test-tools`; for the acceptance code `make acceptance-selftest` and the style check; the **one set** that its brief names, to see the journal or the dev run work; no other set (D-083 item 6) | worker; the verifying agent repeats them |
| A worker changes a service Dockerfile (dev stage only) | `make lint-<service>`, `make test-<service>`, `make boundaries-<service>`; the build of the dev stage; AC-I6-16 for that service | worker; the verifying agent |
| A task changes `.github/workflows/ci.yaml` or the CI step tool | The pull request's CI | worker, lead |
| Integration (T-I6-04) | The real runs that `acceptance.md` names (AC-I6-01 .. 06, AC-I6-15), AC-I6-16; no `make lint`, `make test`, `make audit`, general `make compose-check`, `make contracts` (D-083 item 5, D-084 item 2) | lead |
| Iteration gate | No system set, no `make acceptance-all`, no prod acceptance, no full dev acceptance (D-080 items 3 to 5): the evidence is the checks of `acceptance.md` | lead |

The known intermittent failure of AC-I3-09 (TD-2) does not concern this iteration unless the one set that is run
contains it: the lead chooses a set without it (the set choice is the lead's, with the reason in the plan).

## Resources

No permanent container changes; the memory budget is unchanged (3376 MiB). The host has 5.9 GiB: **the whole dev stack
runs alone, not beside a second whole stack (a system-set run, a second dev stack)**. The commands of TD-6 print the sum of the
limits of what they start and the memory available, the lead's plan says which combinations of the dev stack and the test projects are allowed, and the
rule of D-082 (memory is a limit; load at most 5) applies to the dev stack as to everything else. The collector
records the host load for the whole iteration; the lead puts the peak and the average of each heavy job in
`reports/i6-resources.md`, now also by named block where the journal gives them (D-082 item 3).