# Design, iteration 4

Goes to `/docs/design-i4.md` of the development repository, next to
`/docs/design.md` (iterations 1 and 2) and `/docs/design-i3.md` (iteration 3),
which stay as they are. Protected.

Iteration 4 starts from the code of iteration 3 on `main` of the development
repository. Everything in `/docs/design.md` and `/docs/design-i3.md` that this
file does not change still holds. Where they differ, this file wins.

The owner's decisions behind this iteration are D-066 .. D-069 of the
documentation repository; the contract changes are in `contracts/` (set 1.3.0).
The iteration is a maintenance step between iteration 3 (data and signals) and
iteration Strategy (the owner's strategy): no new business feature except the `M3`
timeframe.

## What changes, in one table

| Area | Change |
| --- | --- |
| CI builds | Toolchain images are built in a separate CI step from a build cache; network downloads happen only when a Dockerfile or a lock file changes; no automatic retry; cache usage reported and cleaned on purpose |
| Security | Symfony packages of the PHP services updated to versions without known advisories; `actions/checkout` updated to a release that runs on Node.js 24; `make audit` passes |
| Images | `gateway` and `strategy-execution` get explicit image names like every other built service; test runs stop producing duplicate images |
| Acceptance | The single suite is split into one **service set** per application service (the service, its infrastructure and contract stubs of its neighbours) and one **system set** (the whole stack, interaction between services). A selection step runs only the sets that a change needs |
| Timeframes | `M3` (three minutes), aggregated from M1 like the other timeframes, served everywhere the others are, with a button on the chart. Done **after** the split, with its checks written in the new structure |

No container is added to the permanent stack. The stubs are test-only
containers of the acceptance image.

## Order of work

1. CI builds from a cache (first, owner decision D-069).
2. Security updates and image names (independent, small).
3. The new acceptance harness, then the move of every existing check into the
   new sets. The split is accepted when every existing check runs in its new
   place and passes against the code of iteration 3 (nothing else has changed
   the services yet).
4. `M3` in the services, and its acceptance checks in the new sets.
5. Integration, the complete run, the report.

## CI builds

Cause, from the CI logs of iterations 2 and 3: `make lint` and `make test`
build the toolchain image of every unit (`<unit>/dev/Dockerfile`) from scratch
on every CI run, because a GitHub runner has no Docker cache. Each run
therefore downloads and compiles the PHP extensions and downloads every
Composer, npm, pip and Go package. Three runs failed in that build
(`install-php-extensions` twice, `composer install` once, twice in a row)
while the code was correct.

Rules:

1. **Separate build step.** A CI step named `Build toolchain images` runs
   before every check. It builds each toolchain image with `docker buildx`
   and loads it into the runner's Docker under the exact tag the Makefile uses
   (`trader-assistant-dev-<unit>:local`, and the other helper images the
   checks build: secrets, govulncheck, contracts, compose check). The checks
   that follow find the images and their own `docker build` is a full cache
   hit; they do no network download for the toolchain.
2. **No package installs at run time.** A check that installs packages inside
   `docker run` (today `make contracts`: `pip install` of the validator's
   requirements; `make audit`: `pip install pip-audit`) gets a small helper
   image instead, with the same pinned versions and hashes, built in the same
   step. The audit still contacts the advisory databases - that is its
   purpose - and stays non-blocking (D-064).
3. **Build cache in GitHub Actions** (`cache-from` / `cache-to` of type `gha`,
   `mode=max`, one `scope` per image, e.g. `dev-strategy-outcomes`). A layer is
   rebuilt only when its inputs change: the Dockerfile, the base image tag or
   the lock file copied into it.
4. **Warm caches on the base branches.** A pull request can read the caches of
   its own ref and of its base branch. The workflow therefore also runs the
   build step (only the build step, no checks) on `push` to `main` and to
   `integration/**`, so that every new pull request finds a warm cache.
5. **No automatic retry.** Neither the workflow nor the Makefile retries a
   failed build or download. A failed build stops the job at the step
   `Build toolchain images`; the checks do not run; the job summary names the
   image whose build failed. It is handled like any other CI failure: the log
   is read and the cause found; a cause in the code is fixed, a cause outside
   it (network, registry, GitHub) is re-run by hand
   (`gh run rerun <run-id> --failed`, or the button). The owner or the lead
   may re-run. The lead reports every failure and re-run to the owner through
   the documentation session (run id, step, cause, action) and records it in
   the state file and the iteration report.
6. **Cache usage is visible.** Every CI run appends to the job summary the
   repository's cache usage (`GET /repos/{owner}/{repo}/actions/cache/usage`:
   total size and number of entries) and the ten largest entries (key, ref,
   size, last used), and raises a warning annotation when the usage reaches
   8 GB of the 10 GB limit of GitHub. The workflow gets `actions: read`, no
   write permission.
7. **Cleaning on purpose.** `make ci-cache-report` prints the same report
   locally (through `gh`), grouped by ref and by scope. `make ci-cache-clean`
   lists the entries proposed for deletion - entries of closed or merged pull
   request refs, and entries not used for `CI_CACHE_MAX_AGE_DAYS` (default 3)
   days - and deletes nothing; with `CONFIRM=1` it deletes exactly the listed
   entries and prints what it deleted. Only the owner, or the lead with the
   owner's consent, runs it with `CONFIRM=1`. A whole scope can be listed and
   deleted with `SCOPE=<scope>` when an image must be rebuilt from scratch.
   GitHub itself still evicts entries unused for 7 days and the least
   recently used entries above 10 GB; the report shows when that happens.
8. Locally nothing changes: the host's Docker keeps its own layer cache.

## Security updates

1. `strategy-management` and `strategy-outcomes`: update `symfony/*` packages to
   the newest patch release of the line in use that has no known advisory
   (in the 7.4 line: 7.4.24 or later at the time of writing). Lock files are
   regenerated by Composer, not edited by hand. A minor or major upgrade of
   the line is not part of this iteration; if no fixed patch release exists
   in the line, file a change request.
2. Every other lock file: `make audit` must exit 0 at the end of the
   iteration. Findings that appear during the iteration are fixed the same
   way (newest fixed patch release); a finding that has no fix is reported in
   the task report and in `reports/i4-summary.md` with the advisory id and is
   not silenced in the audit configuration without a change request.
3. CI: every `uses:` of `.github/workflows/` names a release that runs on
   Node.js 24 (for `actions/checkout`, v5 or later) and stays pinned by the
   full commit hash with the version in a comment. The CI log of the pull
   request shows no Node.js 20 deprecation warning.
4. Decision D-064 is unchanged: the audit in CI reports and does not block.

## Image names

Every service of `deploy/compose.yaml` that has `build:` also has an explicit
`image:` of the form `trader-assistant/<service>:local`:
`trader-assistant/gateway:local` and `trader-assistant/strategy-execution:local`
are added (the other built services already have names). Services that share
an image (`market-data-import`, the workers) keep referring to the image of
their service.

Consequences:

- All Compose projects (working, `ta-test`, `ta-test-*`) use the same image
  names. A test run builds or reuses those images; it never creates a
  project-prefixed copy (`ta-test-gateway`, `ta-test-07-gateway`, ...).
- `make up` always builds, so the working stack never runs an image built from
  another branch without rebuilding it first.
- `make compose-check` fails when a service with `build:` has no `image:` or
  an `image:` outside `trader-assistant/*:local`.
- Duplicate images left on the host by iteration 3 are not deleted by any
  agent. The lead lists them (name, size) in `reports/i4-resources.md`; the
  owner decides.

## Acceptance suite: sets

### Structure

```
/tests/acceptance/
  acceptance/                 shared library (as in iteration 3: clients, contracts, oracle, browser, ...)
  stubs/                      contract stubs (one program, several roles), part of the acceptance image
  sets/
    market-data/              service set of market-data
    strategy-execution/       service set of strategy-execution
    strategy-management/      service set of strategy-management (with its worker)
    strategy-outcomes/        service set of strategy-outcomes (with its worker)
    gateway/                  service set of gateway
    web/                      service set of web
    system/                   system set: the whole stack
  selection.yaml              which changed paths need which sets
  CATALOG.md                  every check id -> set, test, mode; generated and checked
  run-set.sh                  runs one set (start, checks, stop)
  select.py                   computes the sets for a change
```

Each `sets/<name>/` holds the set's checks (pytest), its Compose overlay
(`compose.yaml`) and its runner configuration (stack mode, fixture, speed).
Old directories (`checks/`, `run-fast.sh`, `run-regression.sh`, `lib-i3.sh`)
disappear once every check has moved; the library and the oracle are kept and
reused.

### Service sets

A service set starts:

- the service under test, from the image of `deploy/compose.yaml` and with the
  same configuration rules (environment variables, secret files, user,
  limits); a worker of the same image is part of its service's set;
- the infrastructure the service uses itself, as defined in
  `deploy/compose.yaml` (with `kafka-init` and `rabbitmq-init` when it uses
  them);
- contract stubs in place of the application services it calls, reachable
  under their usual network aliases, so that the service's configuration is
  not changed for the test;
- the acceptance container, which drives the service through its own
  interfaces: REST, Kafka topics, RabbitMQ queues, the browser.

| Set | Service under test | Infrastructure | Stubs (alias) | Driven through |
| --- | --- | --- | --- | --- |
| `market-data` | `market-data`, `market-data-import` | PostgreSQL, Kafka | none | REST, `market.candles.v1`, the import command |
| `strategy-execution` | `strategy-execution` | Kafka, RabbitMQ | `market-data` (history for warm-up) | candles published to `market.candles.v1` by the test, commands to RabbitMQ, events read from `strategy.events.v1`, statuses from RabbitMQ |
| `strategy-management` | `strategy-management` and its worker | PostgreSQL, RabbitMQ, Kafka | none (the test plays the executor on RabbitMQ) | REST, commands read from RabbitMQ, statuses sent by the test, `strategy.runs.v1` |
| `strategy-outcomes` | `strategy-outcomes` and its worker | PostgreSQL, Kafka | none | events published to `strategy.events.v1` by the test, REST |
| `gateway` | `gateway` | Redis, Kafka | `market-data`, `strategy-management`, `strategy-outcomes` | REST, `/ws`, messages published to Kafka by the test |
| `web` | `web` | none | `gateway` (REST and `/ws`) | the browser |

Rules:

1. A service set never starts another application service. The runner checks
   the list of started containers against the table and fails otherwise.
2. A stub answers from the contracts only: every answer and every message it
   produces validates against `/contracts`, every request it receives is
   validated too, and a request that does not match the contract fails the
   check. Scenario data of a stub comes from the fixtures and the oracle, not
   from service code.
3. A stub records the requests it received; checks assert on them (for
   example, that `web` issues one `GET /api/v1/candles` per timeframe switch).
4. Data is fed directly where the contract allows it: the
   `strategy-execution` set publishes the oracle's candles straight to
   `market.candles.v1` instead of waiting for a replay, so the set does not
   depend on the replay pace.
5. Time-dependent behaviour uses the shortest configuration the service
   allows (candle interval, idle timeout, replay rate), stated in the set's
   configuration.
6. A service set publishes no host port. Sets run under their own Compose
   project `ta-test-<set>`; two sets may run one after another without
   cleaning anything by hand.

### System set

The system set starts the whole stack in project `ta-test` exactly as in
iteration 3 (ports offset by 10000, throwaway secrets) and checks what only
the whole stack can show: the path data -> strategy -> stored events -> page,
behaviour across restarts and outages of one service while the others run,
security and access of the deployment, observability, test stack separation.
It runs in replay mode on the fixtures, with one end-to-end scenario in
generator mode.

### Where the existing checks go

Every check of `acceptance.md` (iterations 1, 2) and `acceptance-i3.md` moves
to exactly one set, or is split into a service part and a system part when it
asserts both. The principle:

- an assertion about one service's own contract (REST answers, messages it
  publishes, its reaction to input, its configuration errors, its stored
  data) goes to that service's set;
- an assertion that needs two application services to work together
  (a run started on the page produces events that appear on the chart; a
  restart of one service is survived by the others; data rewound in
  `market-data` fails the run and reloads the page) stays in the system set;
- infrastructure, security, observability and test separation checks stay in
  the system set;
- `make lint`, `make audit`, the real-data smoke and the owner's manual check
  are not in any set: they are steps of the iteration gate.

Guidance for the move (the task produces the exact mapping):

| Set | Typical checks |
| --- | --- |
| `market-data` | AC-I1-04 (candle stream part), AC-I1-06, AC-I1-11, NC-I1-01, AC-I3-02 .. 07, AC-I3-10, the `market-data` part of AC-I3-09 and AC-I3-14, NC-I3-01 .. 03, NC-I3-05 |
| `strategy-execution` | AC-I3-11 (events of each demo strategy against the oracle), AC-I3-12, NC-I1-05, NC-I2-04, NC-I2-06, NC-I2-07, NC-I3-06, NC-I3-07, the run part of AC-I3-09 (`data_rewound`) |
| `strategy-management` | the REST and command parts of AC-I2-06, AC-I2-07, AC-I2-09; NC-I2-02, NC-I2-03, NC-I3-04 |
| `strategy-outcomes` | storage and REST of events, NC-I2-05 |
| `gateway` | AC-I2-02, AC-I2-03, the session part of AC-I2-04, the buffer part of AC-I2-10, NC-I1-02, NC-I1-04, NC-I2-01, NC-I2-08, source proxy, relay of candles and events |
| `web` | AC-I2-05, AC-I2-20, AC-I2-21, AC-I3-13, the page parts of AC-I2-04, AC-I2-08, AC-I3-08 and AC-I3-09 (full load after a rewind), event drawing by type |
| `system` | AC-I1-01, AC-I2-01, AC-I2-08 .. 13, AC-I2-19, AC-I3-01, AC-I3-08, AC-I3-09, AC-I3-14, AC-I2-14 / AC-I3-18 (inspection), AC-I3-16, NC-I3-08, one generator-mode scenario (AC-I3-15) |

Rules of the move:

1. A moved check keeps its pass condition. Re-implementing it against stubs is
   allowed only where the condition is about the service under test; the
   condition itself is not loosened (AGENTS.md hard rule 3).
2. `CATALOG.md` lists every check id of iterations 1 .. 4 with its set, the
   test function(s) and, for a split check, which part went where. A check
   that is intentionally not automated (owner's manual checks, the real-data
   smoke, `make lint`, `make audit`, `make measure`) is listed with the step
   of the iteration gate that covers it. The suite has a self-check that fails
   when an id of the acceptance documents is missing from the catalog, or a
   test names an id that does not exist.
3. Checks that duplicated each other across iterations (for example the three
   "kill the run process" checks NC-I1-05, NC-I2-04, NC-I3-07) may be
   implemented once; the catalog maps all ids to that test and names the
   strictest pass condition, which the test applies.

### Selection

`tests/acceptance/selection.yaml` maps changed paths to sets. `select.py`
reads the changed files (`git diff --name-only <base>...HEAD`, plus
uncommitted changes when run in a working copy) and prints the sets with the
reason for each.

| Changed path | Sets |
| --- | --- |
| `services/<service>/**` | the set of that service |
| `tests/acceptance/sets/<set>/**` | that set |
| `contracts/**` | every service set and the system set |
| `deploy/**`, `Makefile`, `tests/acceptance/acceptance/**`, `tests/acceptance/stubs/**`, `tests/acceptance/*` (runner, selection, image), `tests/fixtures/**` | every service set and the system set |
| Documentation only (`*.md` anywhere, `docs/`, `reports/`, `plans/`, `change-requests/`, `tasks/`), CI files (`.github/**`), `tools/**` that is not used by a set | none |
| Any other path | every set (fail safe), with the reason `unmapped path` |

Rules:

1. Changes in one or more services select only the sets of those services. The
   system set is selected by the rows above, and always runs at the
   integration and iteration gates (below).
2. The base is a variable: `BASE` (default `origin/main`). On a task branch the
   base is the branch it was cut from (`BASE=origin/integration/i4` during
   this iteration); the lead and the verifying agent pass it explicitly.
3. The selection itself is tested without Docker: a table of example changes
   with the expected sets is part of the unit tests of the suite
   (`make acceptance-selftest`).
4. Running a set that the selection did not choose is always allowed.

### When which sets run

| Moment | Sets | Who |
| --- | --- | --- |
| A task changes a service | the sets the selection gives against the task's base | worker before the report; the verifying agent repeats it |
| A task changes contracts, deploy or the shared test code | every set (the selection gives that) | as above |
| Integration of the iteration (all tasks merged into the integration branch) | the system set, then the selection against `origin/main` | lead |
| Iteration gate (before the owner's acceptance) | `make acceptance-all`: every service set and the system set, from a clean state | lead |

### Running and stopping

1. `run-set.sh <set>` builds the images it needs (once; images have fixed
   names), starts the set's project, runs the checks, writes the result to
   `tests/acceptance/.runs/<set>/summary.txt` and the logs next to it, and
   **always** stops and removes its own project with its volumes and network,
   also when a check fails or the run is interrupted (trap on exit and on
   SIGINT/SIGTERM). `ACCEPTANCE_KEEP_STACK=1` keeps the project for debugging;
   the runner then prints how to remove it.
2. At start, a runner removes a leftover project of its own name (only
   `ta-test*` names), so an interrupted run never blocks the next one.
3. The output on the console is the result per check and the failures; full
   logs go to files (D-053, rule 7).
4. `make lint` is not part of any set (it runs in CI and at the iteration
   gate). The lint of the acceptance code (`tests/acceptance/lint.sh`) runs in
   the acceptance image at the start of every set run, over the whole
   acceptance code; it is not part of `make lint` and not of CI (D-076).
5. Every runner prints the duration of the set; `make acceptance-all` prints a
   table of all durations, which the lead copies into `reports/i4-summary.md`.

Targets for the durations (recorded and reported, not pass conditions):
each service set at most 10 minutes including start and stop, the system set
at most 30 minutes, `make acceptance-all` at most 75 minutes. Iteration 3
needed 32 minutes for the fast set and 97 minutes for the regression set.

### Makefile targets

| Target | Does |
| --- | --- |
| `make acceptance` | Runs the sets the selection gives for the current change (`BASE`, default `origin/main`); prints the selection first; nothing selected -> exits 0 with the message `no acceptance set needed` |
| `make acceptance-plan` | Prints the selection and the reasons, runs nothing |
| `make acceptance-set SET=<name>` | Runs one set (`market-data`, ..., `web`, `system`) |
| `make acceptance-system` | Same as `SET=system` |
| `make acceptance-all` | Every service set, then the system set; stops at nothing, reports all; exit code non-zero if any set failed |
| `make acceptance-selftest` | Unit tests of the selection and the catalog self-check; no Docker |
| `make clean-test` | As in iteration 3: removes every `ta-test*` project and its volumes |

`make acceptance-regression` is removed: its checks are distributed over the
sets.

## M3 timeframe

### market-data

- `MARKET_TIMEFRAMES` default becomes `M1,M3,M5,M15,H1`. At start the service
  checks the variable: only values of the contract enum, `M1` always present;
  otherwise it exits with a message naming the variable and the allowed values.
- `Aggregator` gains `M3` (aligned to a minute divisible by 3, UTC). Gap rules,
  closing rules and the end-of-data flush are those of `H1` and `M5`
  (`streams.md` rule 6). Order of publication after an M1 version: `M3`, `M5`,
  `M15`, `H1`.
- Generator mode: `GENERATOR_HISTORY_CANDLES` stays 18000 (6000 M3 candles).
- Start-up rule 9 of `design-i3.md` builds the missing `M3` candles of the
  active source from the stored M1 candles, so an existing database of
  iteration 3 gets M3 without a re-import or a replay restart.
- `GET /api/v1/candles` and `GET /internal/v1/imported-candles` serve `M3`.
- Nothing changes in the storage schema (the timeframe is a text column with no
  enumerated constraint; if the migrations of iterations 1 .. 3 do constrain it,
  a new migration widens the constraint).

### strategy-execution

- The `Timeframe` value object accepts `M3`. A strategy may declare `M3` as main
  or extra timeframe; unit tests cover a test strategy on `M3`. No demo
  strategy is added: the five demo strategies stay on `M5`.
- Warm-up and keys work for `M3` without special cases.

### strategy-management, strategy-outcomes

- Every validation of a timeframe uses the contract enum (`M1`, `M3`, `M5`,
  `M15`, `H1`), including `DEFAULT_STRATEGY_TIMEFRAME`; nothing is hard-coded to
  a list of iteration 2.

### gateway

- REST candles and WebSocket subscriptions accept `M3` through the contract
  enum (no hard-coded list).

### web

- The timeframe switcher shows `M1`, `M3`, `M5`, `M15`, `H1` in this order;
  `timeframe-M3` is the new selector; the remembered timeframe accepts `M3`.
  Default stays `M1`.
- Events are drawn on M3 by the rule of `ws-protocol.md` (the candle whose
  interval contains `event_time`; an M5 event at 10:05 sits on the M3 candle of
  10:03).

## Resources

| Item | Iteration 3 | Iteration 4 | Reason |
| --- | --- | --- | --- |
| Memory limits of the permanent containers | 3376 MiB | unchanged | One more aggregate in `market-data` stays within its 128 MiB |
| Published candles per replayed pair | about 0.9 million rows | about 1.15 million rows | One M3 candle per three M1 candles |
| A service set (peak) | - | service + its infrastructure + stub + acceptance container; at most the memory of the iteration 3 stack | Measured per set |

The host load target is D-057. Running a service set instead of the whole
suite is the main saving of the iteration; `reports/i4-resources.md` records
the duration and the peak load of every set and of `make acceptance-all`.

## Library substitutions

As in iterations 1 .. 3.
