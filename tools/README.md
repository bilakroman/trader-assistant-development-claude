# tools: the common list

Every tool of the repository: the targets of `make` and the directories of `tools/`. Read it before choosing a tool or
writing your own loop or script. A task that adds or changes a tool updates its row and its README.

## How to read the list

- **Result.** `make` turns any non-zero exit of a command into its own exit 2 and prints `Error <n>`; the codes in the
  tables are `<n>`, the code of the command. A missing required variable stops with
  `*** <NAME>=... is required.  Stop.` "stdout" means the result is printed only: no file is written.
- **Bg** (may it run in the background): `yes` - long, start it in the background with a `timeout` prefix;
  `as it is` - start it in the background without an outer `timeout` and without a pipe; `-` - short, no need;
  `no` - needs a terminal or typed input.
- **Internal** targets are steps of other targets: do not call them yourself.
- **(read)** - described by reading the code, not run: the command starts or removes a whole stack, changes the host
  or GitHub, or deletes data.
- `PROJECT` is the Compose project; its default is the production project `trader-assistant`.
- **Secrets** are in `secrets/` of the main working copy, the same from every working copy (git-ignored; printed by
  `tools/stack/secrets-root.sh`): `secrets/deploy/prod/` (default of `SECRETS_DIR`), `secrets/deploy/dev/` (`ta-dev`),
  `secrets/deploy/test/<project>/` (throwaway, removed with the test stack), `secrets/work/` (secrets of the work on the
  project). Never copy them into a working copy, never print a content.

## Start here

| To | Use |
| --- | --- |
| check a change of a service | `make lint-<service>`, `make test-<service>`, `make boundaries-<service>` |
| check a change of the tools | `make lint-tools`, `make test-tools` |
| wait for anything | `make wait-for`, `make ci-wait` (read `wait/AGENT-RULES.md` first) |
| write an entry of a decision or incident log | `make agent-log`, at the moment of the decision |
| try a change in a running stack | `make dev-up`, `make dev-apply`, then `make dev-leave` |
| check acceptance of a service | `make acceptance-dev SERVICE=<service>` |

## All tools and targets

### Checks of code and contracts

| Tool | What it does | Use it when | How | Result | Bg | Details |
| --- | --- | --- | --- | --- | --- | --- |
| `make lint-<unit>` | format check, linters, type check of one service or `tools` (not listed by `make help`) | after a change of the unit, before each commit | `make lint-gateway`, `make lint-tools` | tool output on stdout; 0 pass; a unit without the script prints `nothing to do` | yes | [dev](dev/README.md) |
| `make test-<unit>` | unit tests of one service or `tools` (not listed by `make help`) | the same | `make test-gateway`, `make test-tools` | test output with counts; 0 pass | yes | [dev](dev/README.md) |
| `make boundaries-<service>` | architecture import rules of one service (not listed by `make help`) | the same | `make boundaries-web` | violations as `path:line: message`, then `check-boundaries: 1 service(s), n violation(s)`; 0 clean, 1 violations; an unknown name lists the services | - | [check-boundaries](check-boundaries/README.md) |
| `make boundaries` | the same for all services | a change across services | `make boundaries` | a line per service and a total; 0 / 1 | - | [check-boundaries](check-boundaries/README.md) |
| `make lint` | every `lint-<unit>` and `boundaries` | not by agents on dev (`AGENTS.md`, "Checks of code...", 2) | `make lint` | stops at the first failure; 0 pass (read) | yes | [dev](dev/README.md) |
| `make test` | every `test-<unit>` | not by agents on dev | `make test` | stops at the first failure; 0 pass (read) | yes | [dev](dev/README.md) |
| `make contracts` | validates the contract set | after the contract set changed | `make contracts` | `...: ok` lines and `failures: n`; 0 / 1 | - | [contracts](contracts/README.md) |
| `make compose-check` | checks the rendered Compose configuration against the containers table | after a change of `deploy/compose.yaml` | `make compose-check [SERVICE=<name>]` | `compose-check: ok` or violations; 0, 1 violations, 2 unknown service | - | [compose-check](compose-check/README.md) |
| `make audit` | vulnerability scan of the lock files | CI; on a dependency change | `make audit` | scanner reports; 0 clean; stops at the first scanner with a finding (govulncheck: 3); needs network | yes | [govulncheck](govulncheck/README.md), [pip-audit](pip-audit/README.md) |
| `make elements-plan` | which checks, images and sets a change needs | to know what CI and the selection will run | `make elements-plan BASE=<ref>` | stdout, runs nothing; 0, 2 unreadable list or paths | - | [elements](elements/README.md) |

### Integration and acceptance

| Tool | What it does | Use it when | How | Result | Bg | Details |
| --- | --- | --- | --- | --- | --- | --- |
| `make integration` | integration and smoke tests of all services on `ta-test` | when a task or brief names it | `make integration` | test output; 0 pass; **`ta-test` stays running** (read) | yes | [stack](stack/README.md) |
| `make integration-<service>` | integration tests of one service on a running test project (not listed by `make help`) | after `make test-up` | `make integration-market-data PROJECT=ta-test SECRETS_DIR=<root>/deploy/test/ta-test` (`<root>`: `tools/stack/secrets-root.sh`) | test output; 1 with `test run refused: ...` for a project that is not `ta-test*` (refusal run; tests read) | yes | [stack](stack/README.md) |
| `make integration-replay` | replay-mode `ta-test`, one run of every demo strategy | when a task names it | `make integration-replay` | `== <strategy>` blocks; 0 pass; the stack stays (read) | yes | [stack](stack/README.md) |
| `make outage-strategy-execution` | stops RabbitMQ for 5 s during a run and checks the executor | when a task names it | `make outage-strategy-execution` | test output; 0 pass; the stack stays (read) | yes | [stack](stack/README.md) |
| `make acceptance-plan` | which acceptance sets the change needs and why | before choosing sets | `make acceptance-plan BASE=<ref>` | stdout, runs no set; 0, 2 cannot compare | - | `tests/acceptance/CATALOG.md` |
| `make acceptance-selftest` | selection and catalog self-check, then the plan | after a change of acceptance code or the element list | `make acceptance-selftest` | pytest result and the plan against `BASE`; 0 pass; no stack | yes | `tests/acceptance/CATALOG.md` |
| `make acceptance` | runs the sets the selection gives | when a task or brief names it | `make acceptance BASE=<ref>` | plan, table of sets and durations (also `tests/acceptance/.runs/durations.txt`); 0, 1 a set failed, 2 setup (read) | yes | `tests/acceptance/run-sets.sh` |
| `make acceptance-set` | one set in its own project, removed at the end | when named | `make acceptance-set SET=<set>` | console; `.runs/<set>/summary.txt`, logs, journal; history `~/.claude/run-history/`; 0 pass, 1 fail, 2 unknown set (refusal run; set read) | yes | `tests/acceptance/run-set.sh` |
| `make acceptance-dev` | the dev run of one service on its dev image | after the work on a service, when the brief says so | `make acceptance-dev SERVICE=<service>` | as `acceptance-set`, in `.runs/dev-<service>/`; 1 above load 5 or without the dev image; 2 unknown service; `gateway` and `web` need `dist/` built first (refusal run; run read) | yes | `tests/acceptance/DEV-RUN.md`, [stack](stack/README.md) |
| `make acceptance-system` | the system set in `ta-test` | when named | `make acceptance-system` | as `acceptance-set` (read) | yes | `tests/acceptance/run-set.sh` |
| `make acceptance-all` | every service set, then the system set | when named | `make acceptance-all` | as `acceptance` (read) | yes | `tests/acceptance/run-sets.sh` |
| `make acceptance-measure` | memory and CPU check of a stack with a run of 10 minutes or more | at the iteration gate | `make acceptance-measure PROJECT=<p>` | `tests/acceptance/.runs/measure/measure.md`, last line `AC-I2-15: PASS` or `FAIL`; 2 when the stack is not running (refusal run; check read) | yes | `tests/acceptance/measure-check.sh` |
| `make acceptance-catalog` | regenerates the Tests column of the catalog | only when the write set of the brief has `tests/acceptance` | `make acceptance-catalog` | **writes `tests/acceptance/CATALOG.md`** (no difference when the code is unchanged); 0 | - | `tests/acceptance/CATALOG.md` |

### Working (production) stack

| Tool | What it does | Use it when | How | Result | Bg | Details |
| --- | --- | --- | --- | --- | --- | --- |
| `make up` | builds and starts all containers, waits up to 300 s | the owner's stack; agents do not use it for checks | `make up [PROJECT=<p>]` | `all containers are ready` (0) or the containers not ready (1); creates containers and volumes; checks the secrets first (read) | yes | `deploy/wait-ready.sh` |
| `make down` | stops and removes containers and network | to stop a stack | `make down [PROJECT=<p>]` | compose output; 0 also when nothing runs; volumes stay | - | [stack](stack/README.md) |
| `make clean` | `down` and removes the **named volumes (data)** of `PROJECT` | for the working data only with the owner's consent | `make clean PROJECT=<p>` | compose output naming the removed volumes; 0; images, `dist/`, secrets stay | - | [stack](stack/README.md) |
| `make import-histdata` | imports histdata CSV files into PostgreSQL | before replay mode | `make import-histdata HISTDATA_DIR=<dir> [HISTDATA_INSTRUMENTS=..] [IMPORT_ARGS=--replace]` | importer log; changes the database; 0; 1 without a directory or for a refused import (refusal run; import read) | yes | `services/market-data/README.md` |
| `make replay-reset` | deletes replayed candles of `MARKET_INSTRUMENT` | before repeating a replay | `make replay-reset [PROJECT=<p>]` | `psql` output; deletes rows; 1 while `market-data` runs (read) | - | `Makefile` |
| `make secrets` | creates the missing secret files with random values | before the first start | `make secrets [SECRETS_DIR=<dir>]` | `created n secret file(s)` and the names; files; 0 | - | [secrets](secrets/README.md) |
| `make set-password` | writes the application account (`app_account`) | to set or change it | `make set-password [SECRETS_DIR=<dir>]`, three lines on stdin or typed | `account '<name>' written` (0) or `error: ...` (1); replaces the file | no | [secrets](secrets/README.md) |
| `make check-secrets` | checks that every secret file exists (not listed by `make help`; `make up` runs it) | to check a secrets directory | `make check-secrets [SECRETS_DIR=<dir>]` | silent (0) or `missing secret file ...` lines (1) | - | [secrets](secrets/README.md) |
| `make admin-info` | administrator endpoints, users, password file paths | to open an admin UI | `make admin-info` | a table on stdout, never a password; 0 | - | `deploy/admin-info.sh` |
| `make admin-tools-up` | starts Kafka UI on 127.0.0.1:8081 | to look into Kafka | `make admin-tools-up` | compose output; 0 (read) | - | `deploy/admin-info.sh` |
| `make admin-tools-down` | stops and removes Kafka UI | after it | `make admin-tools-down [PROJECT=<p>]` | compose output; 0 also when not running | - | `deploy/admin-info.sh` |
| `make infra-check` | negative access checks of the running working stack | after a change of accounts or ACLs | `make up`, then `make infra-check` | `PASS` / `FAIL` lines; 0 / 1 (read) | yes | [infra-check](infra-check/README.md) |
| `make measure` | memory and CPU table of the running containers | resource reports | `make measure [PROJECT=<p>]` | table on stdout; 0; 1 no containers | - | [measure](measure/README.md) |

### Test and dev stacks

| Tool | What it does | Use it when | How | Result | Bg | Details |
| --- | --- | --- | --- | --- | --- | --- |
| `make test-up` | starts `ta-test` on throwaway secrets and test ports | before `integration-<service>` | `make test-up` | as `up`; the stack stays (read) | yes | [stack](stack/README.md) |
| `make clean-test` | removes **every** `ta-test*` project, also the running sets of other agents | only when no other agent has a test project | `make clean-test` | `removing project <p>` lines; 0; 1 a removal failed (read) | - | [stack](stack/README.md) |
| `make dev-up` | starts the shared `ta-dev` with debug, builds `dist/` of `gateway` and `web`, records your services; restarts the services named in `SERVICES=` that already have a container, not their dependencies or shared services | to work on a service in a stack, or to restart it | `make dev-up [SERVICES="<svc> ..."] [FORCE=1]` | services, sum of memory limits, `all containers are ready`, page address; 1 failed or refused project, 3 memory, 4 service held by another agent | yes | [stack](stack/README.md) |
| `make dev-apply` | applies the working copy of one running service | after a change | `make dev-apply SERVICE=<svc>` | `dev-apply: <svc> applied in N ms` (`web`: `web built in N ms`); 0; 2 no such service; 4 held by another agent | - | [stack](stack/README.md), `deploy/dev/<svc>.md` |
| `make dev-status` | users, containers, secrets directory, page address | before using the dev stack | `make dev-status` | registry lines and `compose ps`; 0; drops entries of ended agents | - | [stack](stack/README.md) |
| `make dev-leave` | releases your services; the last agent runs `dev-down` | when your work on the stack ends | `make dev-leave` | registry change, containers removed when you were the last; 0 | - | [stack](stack/README.md) |
| `make dev-down` | removes the containers of `ta-dev`; volumes and secrets stay | only when nobody else holds a service | `make dev-down` | compose output; 1 refused, the holders listed | - | [stack](stack/README.md) |
| `make dev-clean` | lists, with `CONFIRM=1` removes, containers, networks, volumes and secrets of `ta-dev` | `CONFIRM=1` only with the owner's consent | `make dev-clean [CONFIRM=1]` | the list; without `CONFIRM=1` removes nothing and ends 1 (`CONFIRM=1` read) | - | [stack](stack/README.md) |
| `make dev-set-password` | writes the application account of the dev stack | before `dev-up` when there is none | `printf '%s\n%s\n%s\n' <name> "$p" "$p" \| make dev-set-password` | `account '<name>' written`; 0 / 1 | no | [stack](stack/README.md) |

### Agents, waiting, limits and load

| Tool | What it does | Use it when | How | Result | Bg | Details |
| --- | --- | --- | --- | --- | --- | --- |
| `make wait-for` | one wait for a process, file, CI run, container or probe | every wait | `make wait-for WAIT="pid N\|file P\|ci-run ID\|container NAME\|probe -- CMD" [RESULT_FILE=<f>]` | line `wait-for: RESULT=...`; 0 done, 10 failed, 1 error, 5 stuck, 3 timeout; a file only with `RESULT_FILE` | as it is | [wait](wait/README.md), [rules](wait/AGENT-RULES.md) |
| `make wait-sweep` | processes left under a directory | before a final report; the lead after each report | `make wait-sweep DIR=<dir> [KILL=1]` | the list; 0 none or all ended, 6 leftovers; `KILL=1` ends them | - | [wait](wait/README.md) |
| `make ci-wait` | waits for the CI of a pull request | after a push of a branch with a pull request | `make ci-wait [PR=<n>]` | run URL, failed steps, `passed` or `failed`; 0, 1, 2 bad input, 124 timeout | as it is | [ci-wait](ci-wait/README.md) |
| `make agent-status` | state of the agents, background tasks, plans | the owner asks for status; before reporting a worker stuck | from the main copy: `make agent-status [ARGS=--line]` | report on stdout; 0 no alerts, 2 alerts, 1 cannot run (for example from a worktree: no transcript directory) | - | [agent-status](agent-status/README.md) |
| `make agent-status-watch` | the same, refreshed every 30 s | the owner watches | `make agent-status-watch` | full-screen view until Ctrl+C | no | [agent-status](agent-status/README.md) |
| `make usage-statusline-install` | installs the usage status line | once per machine, again after a change of the tool | `make usage-statusline-install` | **writes `~/.claude/usage-limit/` and `~/.claude/settings.json`**; 0 / 1 | - | [usage-limit](usage-limit/README.md) |
| `make usage-check` | the 5-hour usage level | before a worker or a heavy job | `make usage-check` | one line; 0 normal, 3 hold heavy work, 4 pause, 1 no fresh data | - | [usage-limit](usage-limit/README.md) |
| `make usage-wait-stop` | waits for the 90 % threshold | the lead, while work runs | `make usage-wait-stop` | `PAUSE` line; 0 pause, 3 six hours passed, 1 error | as it is | [usage-limit](usage-limit/README.md) |
| `make usage-wait-resume` | waits for the window reset plus 5 minutes | the lead, after a pause | `make usage-wait-resume` | `RESUME` line; 0, 1 error | as it is | [usage-limit](usage-limit/README.md) |
| `make load-collector-start` | starts the host load collector (detached) | at the start of an iteration | `LOAD_TAG=<tag> make load-collector-start` | a line with pid and file; CSV rows in `LOAD_MONITOR_DIR`; 0 also when it already runs | - | [load-monitor](load-monitor/README.md) |
| `make load-collector-stop` | stops the collector | at the end | `make load-collector-stop` | `collector stopped`; 0 | - | [load-monitor](load-monitor/README.md) |
| `make load-collector-status` | whether it runs, newest file, cleanup request | to check the collector | `make load-collector-status` | lines on stdout; 0 also when not running | - | [load-monitor](load-monitor/README.md) |
| `make load-wait-critical` | ends once on critical load | the lead, while work runs | `make load-wait-critical` | result line; 0 critical, 1 error, 3 six hours passed, 4 collector stopped | as it is | [load-monitor](load-monitor/README.md) |
| `make owner-message` | one message to the owner by the Telegram Bot API | only when `AGENTS.md`, "Telling the owner", says so | `make owner-message LABEL=Решение\|Прерывание\|Пауза TEXT="..."` | one line, no file; 0 sent, 1 send failed, 2 refused label or text, 3 token or chat id unusable; no retry; needs network | - | [owner-message](owner-message/README.md) |
| `make agent-log` | appends one entry to a log file; the command sets the time (UTC) | every entry of a decision log or of the incident log, at the moment of the decision | `make agent-log LOG=<file> AUTHOR=<name> TEXT="..."` (a relative `LOG` is taken from the main working copy) | one line in `LOG`: `<time>Z <author>: <text>`; 0 written, 1 write failed, 2 refused (no log, blank author or text, line break), file unchanged | - | [agent-log](agent-log/README.md) |
| `make run-times` | time of a run by blocks | to analyse the duration of runs | `make run-times RUN=<id\|path\|latest\|list> [COMPARE=..] [LOAD=1]` | table on stdout, read only; 0 / 1 | - | [run-times](run-times/README.md) |
| `make ci-times` | steps of a CI run as CSV | to analyse CI time | `make ci-times RUN=<run id> [OUT=<dir>] [FROM_FILE=<json>]` | CSV on stdout; with `OUT` also `<dir>/ci-<id>.csv`, never overwritten (1) | - | [run-times](run-times/README.md) |

### CI cache and help

| Tool | What it does | Use it when | How | Result | Bg | Details |
| --- | --- | --- | --- | --- | --- | --- |
| `make ci-cache-report` | usage of the Actions cache | cache questions | `make ci-cache-report [CI_CACHE_FORMAT=github]` | tables on stdout; 0 | - | [ci-cache](ci-cache/README.md) |
| `make ci-cache-clean` | lists cache entries to delete; `CONFIRM=1` deletes them | `CONFIRM=1` only with the owner's consent | `make ci-cache-clean [SCOPE=..] [CONFIRM=1]` | list and `Dry run: nothing deleted`; 0 (`CONFIRM=1` read) | - | [ci-cache](ci-cache/README.md) |
| `make help` | the targets with one line each | to find a target | `make help` (also plain `make`) | stdout; 0 | - | this file |

### Internal targets

| Tool | What it does | Use it when | How | Result | Bg | Details |
| --- | --- | --- | --- | --- | --- | --- |
| `make integration-run` | internal: the test steps of `integration` | never directly | run by `integration` | as `integration` (read) | - | [stack](stack/README.md) |
| `make replay-flow-run` | internal: the steps of `integration-replay` | never directly | run by `integration-replay` | as `integration-replay` (read) | - | [stack](stack/README.md) |
| `make outage-run` | internal: the steps of `outage-strategy-execution` | never directly | run by that target | as that target (read) | - | [stack](stack/README.md) |
| `make test-secrets` | internal: throwaway secrets of a test project | never directly | run by `test-stack-up` | secret files; refuses other projects (read) | - | [stack](stack/README.md) |
| `make test-stack-up` | internal: `test-secrets` and `up` for a test project | never directly | run by `test-up`, `integration` | as `up` (read) | - | [stack](stack/README.md) |
| `make acceptance-image` | internal: builds the acceptance image | never directly | run by the `acceptance-*` targets | a Docker image | - | `tests/acceptance/CATALOG.md` |
| `make secrets-image` | internal: builds the secrets image | never directly | run by the `secrets` targets | a Docker image | - | [secrets](secrets/README.md) |
| `make ci-image-names` | internal: names of the toolchain images (CI) | never directly | run by the CI workflow | one line on stdout; 0 | - | [CI rules](elements/CI-RULES.md) |
| `make ci-image-<name>` | internal: builds or pulls one image with the Actions cache (CI) | never directly | run by the CI workflow | a Docker image; needs the CI builder (read) | - | [CI rules](elements/CI-RULES.md) |

## Directories and files of `tools/`

| Directory or file | Targets | Description |
| --- | --- | --- |
| `agent-log/` | `agent-log` | [README](agent-log/README.md) |
| `agent-status/` | `agent-status`, `agent-status-watch` | [README](agent-status/README.md) |
| `check-boundaries/` | `boundaries`, `boundaries-<service>` | [README](check-boundaries/README.md) |
| `ci-cache/` | `ci-cache-report`, `ci-cache-clean` | [README](ci-cache/README.md) |
| `ci-wait/` | `ci-wait` | [README](ci-wait/README.md) |
| `compose-check/` | `compose-check` | [README](compose-check/README.md) |
| `contracts/` | `contracts` | [README](contracts/README.md) |
| `dev/` | `lint-tools`, `test-tools` | [README](dev/README.md) |
| `elements/` | `elements-plan`; also `tools/elements/elements` | [README](elements/README.md), [CI rules](elements/CI-RULES.md) |
| `govulncheck/` | `audit` | [README](govulncheck/README.md) |
| `infra-check/` | `infra-check` | [README](infra-check/README.md) |
| `load-monitor/` | `load-collector-*`, `load-wait-critical` | [README](load-monitor/README.md) |
| `measure/` | `measure` | [README](measure/README.md) |
| `owner-message/` | `owner-message` | [README](owner-message/README.md) |
| `pip-audit/` | `audit` | [README](pip-audit/README.md) |
| `run-times/` | `run-times`, `ci-times` | [README](run-times/README.md) |
| `secrets/` | `secrets`, `set-password`, `check-secrets` | [README](secrets/README.md) |
| `stack/` | `dev-*`, `test-up`, `clean-test`, `integration*` | [README](stack/README.md) |
| `usage-limit/` | `usage-*` | [README](usage-limit/README.md) |
| `wait/` | `wait-for`, `wait-sweep` | [README](wait/README.md), [rules](wait/AGENT-RULES.md) |
| `requirements-dev.in`, `requirements-dev.txt` | image of `dev/` | Python tooling of the dev image (ruff, mypy, pytest): `.in` is the source, `.txt` is hash-locked |
| `.dockerignore` | image of `dev/` | build context of the `tools` image |
