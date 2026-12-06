# Plan lead-i6
Agent: lead, Claude Sonnet 5.5   Started: 2026-12-06   Branch: integration/i6 (records on `records/i6`)

## Context collected

Read: `AGENTS.md`, `docs/design-i6.md` (all), `docs/acceptance-i6.md` (all), `tasks/T-I6-00 .. 04`, `tools/elements/CI-RULES.md`,
`tools/wait/AGENT-RULES.md`, `plans/lead-i5.md` and `reports/i5-findings.md` (as the model). Code read by section:
`tests/acceptance/run-set.sh` (all), `run-sets.sh` (all), `acceptance/bridge.py`, `CATALOG.md` (head), `sets/*/set.env` (two),
`Makefile` (targets `acceptance*`, `compose-check`, `up`, `clean`, `load-*`, image macros), `tools/stack/guard.sh`, `test-stack.mk`,
`tools/dev/lint.sh`, `test.sh`, `tools/elements/elements.toml` (tool elements), `tools/load-monitor/README.md`,
`services/strategy-outcomes/Dockerfile`, `deploy/compose.yaml` (service list, `name:`, `secrets:`, `volumes:`).

State at start: `integration/i6` clean at 7d4f70e (package 1.3.0); no i6 plan, state, briefs or reports existed.
Host: load 0.2, 4.9 GB memory available of 5.9, **9.4 GB free disk (83 % used)**, usage 22 %. Collector started with
`LOAD_TAG=i6` (file `load-2026-12-06-i6.csv`), monitor `make load-wait-critical` and `make usage-wait-stop` running in the background.
`make acceptance-selftest` on the clean branch fails: ids AC-I6-01 .. NC-I6-05 have no row (findings 1).

### Facts that differ from, or are missing in, the task text

| # | Fact | Effect |
| --- | --- | --- |
| F1 | The package carries no `CATALOG.md` rows; the self-check fails on the clean branch (precedent: i5 CR-T-I5-03-1, owner option 1) | T-I6-01-1 adds rows for **all** 22 new ids (AC-I6-01 .. 17, NC-I6-01 .. 05) with mode `gate`; each later brief refines the rows of its own ids. Recorded as a decision, not a change request (same rule the owner gave in i5) |
| F2 | `tools/dev/lint.sh` and `test.sh` list tools by name; `tools/elements/elements.toml` maps tool paths to checks and images; `tools/README.md` lists tools | A new tool (`tools/run-times`) is added to those four files by the brief that creates it (T-I6-01-2) |
| F3 | The `dev` stage of a service Dockerfile is a **toolchain** image (`trader-assistant-dev-<unit>:local`, lint and test on mounted code); it is not a runnable service image. TD-6 needs a runnable permanent dev image | The TD-6 (a) briefs decide per language: run the service from the existing `dev` image with the code mounted and a different command, or add a new stage beside `dev` (allowed; `base` and `prod` stay, AC-I6-16). A need to change an existing file of `deploy/` is a change request |
| F4 | `run-set.sh` removes `.runs/<set>` at start (`rm -rf "${RUN_DIR}"`) and builds with `docker compose build` of the prod targets | The history lives outside (see D2); the dev run (T-I6-03-4) needs a different image source for the build step |
| F5 | `tools/stack/guard.sh` accepts only the test pattern and refuses the working project; `run-set.sh` has its own project check | The dev project must be refused by both, and dev commands refuse everything else (NC-I6-03) |
| F6 | Disk: 9.4 GB free | Six permanent dev images plus a test run may not fit; the lead checks `df` before each heavy job and asks the owner before anything is removed |
| F7 | `run-set.sh` runs the checks in the acceptance container with no Docker access; a check that needs the host uses the bridge (`bridge.py`, operations of `sets/<set>/ops.sh` run by `bridge_loop` in the runner process) | The blocks of scenario operations (configuration change, restart, failure) are written by the bridge loop around each operation, by the operation name; no check assertion changes |

## Decisions of the lead (refinements of entries the package leaves open)

| # | Decision | Reason |
| --- | --- | --- |
| D1 | Service set of AC-I6-01 .. 06 and NC-I6-01 .. 02: **`strategy-outcomes`** (two containers `strategy-outcomes` and `strategy-outcomes-worker`, Kafka and Postgres behind them) | It has no AC-I3-09 (that id is in market-data, strategy-execution, gateway, web, system); it is the smallest set that has a restart-free, short run; PHP, so the same service is the PHP example of the dev apply. `ACCEPTANCE_FORCE_FAIL=1` exists in `run-set.sh` and `sets/common/test_set_start.py` |
| D2 | History: `~/.claude/run-history/<set>/<run-id>/` (variable `RUN_HISTORY_DIR`), run id `<UTC YYYYMMDDTHHMMSSZ>-<set>`; the runner **copies** `journal.csv`, `durations.txt` and `summary.txt` there at its exit; no tool deletes in it | Outside git, outside `.runs`, beside the collector's `~/.claude/dev-monitoring/` but not in it (that directory has its own cleanup request); survives `make clean-test` and a new branch |
| D3 | Journal file `${RUN_DIR}/journal.csv`; the names of the blocks are fixed in one file `tests/acceptance/journal-blocks.txt` read by `journal.sh`; the analysis does not depend on the list | One place for the names; a self-check test compares the names used in the code with the file |
| D4 | Commands: `make run-times RUN=<id|path> [COMPARE=<id> ...] [LOAD=1]`, `make ci-times RUN=<github run id>`; tool `tools/run-times/` (Python 3.12, standard library, own `README.md`) | Names of the package kept |
| D5 | Dev project `ta-dev`, offset +7500, commands `make dev-up [SERVICES=...]`, `dev-apply SERVICE=`, `dev-status`, `dev-down`, `dev-clean [CONFIRM=1]`, `acceptance-dev SERVICE=`; secrets in `~/.claude/ta-dev/secrets/` (outside the repository, git-ignored by location, never committed) | Names of the package kept |
| D6 | Overlay files are **new** files only: `deploy/compose.dev.yaml` (project-wide: debug, ports, volumes) and one file per service `deploy/dev/<service>.yaml` | One service, one file: briefs of different languages do not share a path |
| D7 | Combinations that fit (host 5.9 GB, whole stack 3376 MiB of limits): the whole dev stack runs **alone**; a dev part (up to about 1.5 GB) may run beside one service-set project; never the whole dev stack beside any test project; two test projects never at once (heavy jobs go one at a time anyway). Measured numbers come from T-I6-02-4 and replace this line | D-082 item 5, design "Resources" |

## TD-7 (T-I6-01): time of runs by named blocks

Requirements: R7.1 named blocks (design TD-7 item 1); R7.2 CSV `time,run,set,block,event,result`, closed on failure, timeout, SIGINT, SIGTERM
(item 2, NC-I6-01); R7.3 existing outputs unchanged (item 3, AC-I6-03); R7.4 `--durations` saved (item 4, AC-I6-02); R7.5 CI steps in the same CSV form
(item 5, AC-I6-06); R7.6 analysis for one run and a comparison, history that survives (item 6, AC-I6-04); R7.7 load and memory per block by joining the
collector CSV, snapshot fallback, a missing collector never stops a run (item 7, AC-I6-05, NC-I6-02); R7.8 no threshold, no verdict (item 8); R7.9 no
decision on parallel builds or dependency storage (item 9).

Current: `run-set.sh` has `step NAME COMMAND...` with `STAGE` (leftover, build, lint, secrets, prepare, start, ready, checks, host-checks, finish,
final-checks); `on_exit` removes the project and writes `summary.txt`; `sample_load` writes `load.log`; `bridge_loop` runs operations of
`sets/<set>/ops.sh`; `run-sets.sh` loops sets and prints `durations.txt`. No journal, no per-check time, no history.

Target: `tests/acceptance/journal.sh` (functions `journal_begin NAME`, `journal_end NAME RESULT`, `journal_check ID RESULT`, `journal_close_open RESULT`, snapshot
helper) sourced by `run-set.sh`; `step` writes the block of its stage (name from the table in the brief); `on_exit` closes every open block (`failed` or
`interrupted`); `bridge_loop` writes the block `operation:<name>` around each operation; `run-sets.sh` writes `journal-all.csv` beside its table without
changing the table; pytest runs with `--durations=0` into `durations.txt`; the checks' results go in as `check` rows; `tools/run-times` analyses.

Split (sub-branches `task/T-I6-01-1`, `-2` in two worktrees, merged by the lead into `task/T-I6-01`; then `-3`, `-4` on `task/T-I6-01`):
- **T-I6-01-1** (opus): journal writer, blocks in the runner and the bridge loop, `--durations`, history copy, snapshot fallback, journal README, selftest tests incl. AC-I6-03 samples, `CATALOG.md` rows of all 22 ids. Parallel with -2.
- **T-I6-01-2** (sonnet): `tools/run-times`: parsing, durations and shares, unaccounted line, slowest checks, comparison, history reading, join with the collector CSV, `snapshot` marking; `make run-times`; the four tool lists; unit tests on recorded CSV samples written by the worker from the format of D3 (the real journal arrives with -1).
- **T-I6-01-3** (sonnet, after -2): `ci-times` in `tools/run-times` (GitHub run data to the CSV form, step times, job remainder line), recorded sample of a real CI run of iteration 5, `make ci-times`.
- **T-I6-01-4** (opus, after -1, -2, -3 merged into `task/T-I6-01`): the real runs: AC-I6-01 .. 05, NC-I6-01, NC-I6-02 on `strategy-outcomes`, README of commands, `reports/T-I6-01.md`, the pull request, CI. Heavy.
- **T-I6-01-V** (sonnet): repeats the V items of the task.

Verification (H = heavy): -1: `make acceptance-selftest`, style check of the acceptance code (`tests/acceptance/lint.sh` through the image), one set run (H) to see the journal; -2 and -3: `make lint-tools`, `make test-tools`; -4: the runs (H, one at a time): AC-I6-01 run, second run `ACCEPTANCE_FORCE_FAIL=1`, SIGINT run, run with the collector stopped. CI of the pull request.
Risks: a `begin` left open by the trap order in `run-set.sh` (the exit trap closes blocks before it removes the project, and the journal is written even when `RUN_DIR` is half built); a bash function writing under `set -u`; a block counted twice in nested blocks (the tool counts a time slice once, the innermost block owns it, the parent shows its own remainder); the collector CSV has 15 s resolution (short blocks marked as such).

## TD-6 (a) (T-I6-02): the permanent dev environment

Requirements: R6.1 project `ta-dev`, own ports (+7500), secrets, volumes, names refused by the test patterns (items 1, 5; AC-I6-07, NC-I6-03); R6.2 whole stack or named
parts, debug on, address printed, memory printed before the start, account settable (item 2; AC-I6-17); R6.3 code from the working copy of an agent, per-service variable, default repository root (item 3; AC-I6-09); R6.4 apply command per service and a
written description for each of the six (item 4; AC-I6-08); R6.5 clean with explicit confirmation, never touches other projects, test commands refuse the dev project (item 5; AC-I6-10, NC-I6-03); R6.6 no limit changes (item 6; AC-I6-11); R6.7 no change of existing `deploy/` files (item 7; AC-I6-11, AC-I6-16).

Current: see F3, F5. Services run only from prod images through `deploy/compose.yaml`; the Makefile has `up`, `down`, `clean` for `$(PROJECT)`; the test commands are in `tools/stack/`.

Target: `deploy/compose.dev.yaml` and `deploy/dev/<service>.yaml` (new), `tools/stack/dev-*.sh` and `dev-stack.mk` (new, included by the Makefile), guards that make dev and test commands refuse each other's project, per-service `deploy/dev/<service>.md` descriptions.

Split (sequential waves; waves share no path):
- **T-I6-02-1** (opus): project, ports, secrets, volumes, guards, `dev-up`/`dev-status`/`dev-down`/`dev-clean`, the memory print, the whole-stack debug in `compose.dev.yaml`, unit tests, tests of the guard in both directions. Owns `Makefile` and `tools/stack/**` for this wave.
- **T-I6-02-2** (sonnet): PHP (`strategy-management`, `strategy-outcomes`) and Go (`market-data`): `deploy/dev/<service>.yaml`, apply script, description. May add a stage beside `dev` to the service Dockerfile (F3).
- **T-I6-02-3** (sonnet): Python (`strategy-execution`), Node (`gateway`), `web`: same. Parallel with -2.
- **T-I6-02-4** (opus): `make dev-apply` for all six, working-copy variables (AC-I6-09), clean and protections (AC-I6-10, NC-I6-03), AC-I6-07 .. 11, **AC-I6-17 whole stack once and alone** (H), memory and combinations, `reports/T-I6-02.md`, pull request.
- **T-I6-02-V**.

Verification: -1: `make lint-tools`, `make test-tools`, `make acceptance-selftest`; -2, -3: `make lint-<service>`, `test-<service>`, `boundaries-<service>` of each service whose Dockerfile gained a stage, the build of the dev stage (H, one at a time), `docker compose config` of the overlay with the prod file; -4: AC-I6-07 .. 11 on small parts, AC-I6-17 (H, alone, memory checked first).
Risks: a dev image that cannot run the service (F3); a limit changed by accident in the overlay (AC-I6-11 compares `docker compose config` of prod and dev); debug on in the prod configuration; the disk (F6); a secret path inside the repository.

## TD-6 (b) (T-I6-03): the dev acceptance

Requirements: R6.9 kind of every test and row, generated column, self-check, counts (item 9; AC-I6-14, NC-I6-05); R6.10 `compose-check` of one service, sum removed (item 10; AC-I6-12, NC-I6-04); R6.11 user and secrets checks per service (item 11; AC-I6-13); R6.12 dev run of one service (item 12; AC-I6-15); R6.13 system set unchanged (item 13).

Split:
- **T-I6-03-1** (opus): kinds (markers in every test file under `tests/acceptance/sets/**`, `selftest/`, `gate/`; `setcatalog.py`, `CATALOG.md` Kind column; self-check; counts). Parallel with T-I6-02-1.
- **T-I6-03-2** (sonnet): `tools/compose-check` one-service mode, removal of the sum, tests with a mutated copy, `Makefile` target `compose-check` (`SERVICE=`), README note. The only brief of its wave that edits `Makefile`; runs with T-I6-02-2/-3 (they do not edit `Makefile`).
- **T-I6-03-3** (sonnet, after -1): user and secrets checks per service in `sets/common/` (a new test file and a new bridge operation file); needs a host fact collection (image config, environment) through the bridge.
- **T-I6-03-4** (opus, after T-I6-02, -1, -3 merged): `make acceptance-dev SERVICE=`, README, the real dev run (H) AC-I6-15, `reports/T-I6-03.md`, pull request.
- **T-I6-03-V**.

Verification: `make lint-tools`, `make test-tools`, `make acceptance-selftest`, style check of the acceptance code; -4: the one dev run on `strategy-outcomes` (H).
Risks: a test whose kind is unclear (marked `prod`, listed); the dev run needing an image source different from `docker compose build` of prod (F4); the self-check of the whole catalogue fails until every row has its kind (-1 writes all, by hand where no test).

## T-I6-04: integration and report (lead)

AC-I6-16 on the integrated branch (builds of six prod images, one at a time, H; first once by hand the cache warm-up of D-089 item 2), the real runs not yet done on the integrated code, `reports/i6-summary.md`, `i6-resources.md`, `i6-findings.md`, `i6-pushes.md`. Heavy; one at a time.

## Order table

| Brief | Depends on | Parallel with | Write set | Heavy jobs | Log dir (`/tmp/ta-i6/<brief>/`) | Model |
| --- | --- | --- | --- | --- | --- | --- |
| T-I6-01-1 | T-I6-00 | -2 | `tests/acceptance/journal.sh`, `journal-blocks.txt`, `run-set.sh`, `run-sets.sh`, `JOURNAL.md`, `sets/*/ops.sh`, `selftest/test_journal*.py` + `selftest/samples/**`, `CATALOG.md`, `acceptance/setcatalog.py` only if the table needs it | one set run | `01-1/` | opus (traps, nesting) |
| T-I6-01-2 | T-I6-00 | -1 | `tools/run-times/**`, `tools/dev/lint.sh`, `tools/dev/test.sh`, `tools/elements/elements.toml`, `tools/README.md`, `Makefile` (`run-times` target + `.PHONY` only) | none | `01-2/` | sonnet |
| T-I6-01-3 | -2 | none | `tools/run-times/**` (the `cisteps` module, tests, sample), `Makefile` (`ci-times` target) | none | `01-3/` | sonnet |
| T-I6-01-4 | -1, -2, -3 merged into `task/T-I6-01` | none | `reports/T-I6-01.md`, `tools/run-times/README.md`, `tests/acceptance/JOURNAL.md` (text only) | 4 set runs, one at a time | `01-4/` | opus |
| T-I6-01-V | -4 | none | `plans/T-I6-01-V.md` only | repeats V items | `01-V/` | sonnet |
| T-I6-02-1 | T-I6-01 merged | T-I6-03-1 | `deploy/compose.dev.yaml` (new), `tools/stack/**`, `Makefile` (`dev-*` targets), `tools/elements/elements.toml` only if needed | none | `02-1/` | opus |
| T-I6-02-2 | -1 | -3, T-I6-03-2 | `deploy/dev/{strategy-management,strategy-outcomes,market-data}.{yaml,md}`, `tools/stack/dev-apply/{php,go}.sh`, `services/{strategy-management,strategy-outcomes,market-data}/Dockerfile` (a new stage only) | dev stage builds, one at a time | `02-2/` | sonnet |
| T-I6-02-3 | -1 | -2, T-I6-03-2 | `deploy/dev/{strategy-execution,gateway,web}.{yaml,md}`, `tools/stack/dev-apply/{python,node,web}.sh`, `services/{strategy-execution,gateway,web}/Dockerfile` (a new stage only) | dev stage builds | `02-3/` | sonnet |
| T-I6-02-4 | -2, -3 | T-I6-03-3 | `reports/T-I6-02.md`, `tools/stack/README.md`, fixes inside the paths of -1 .. -3 only after the lead names them | AC-I6-17 whole stack, alone | `02-4/` | opus |
| T-I6-02-V | -4 | | `plans/T-I6-02-V.md` | repeats V items | `02-V/` | sonnet |
| T-I6-03-1 | T-I6-01 merged | T-I6-02-1 | `tests/acceptance/sets/**/*.py` (marker lines only), `selftest/**`, `gate/**`, `acceptance/setcatalog.py`, new `acceptance/kinds.py`, `CATALOG.md` | selftest | `03-1/` | opus |
| T-I6-03-2 | T-I6-01 merged, T-I6-02-1 merged (Makefile) | T-I6-02-2, -3 | `tools/compose-check/**`, `Makefile` (`compose-check` target), `tools/compose-check/README.md` | none | `03-2/` | sonnet |
| T-I6-03-3 | -1 merged | T-I6-02-4 | `tests/acceptance/sets/common/test_service_*.py` (new), `sets/common/ops.sh` (new), `run-set.sh` (one `source` line), `CATALOG.md` | one set run | `03-3/` | sonnet |
| T-I6-03-4 | T-I6-02, -1, -2, -3 merged | none | `tests/acceptance/run-dev.sh` (new), `run-set.sh` (image source), `Makefile` (`acceptance-dev`), `tests/acceptance/README` text, `reports/T-I6-03.md` | one dev run | `03-4/` | opus |
| T-I6-03-V | -4 | | `plans/T-I6-03-V.md` | repeats V items | `03-V/` | sonnet |

Parallel pairs share no path: -01-1/-2 (tests/acceptance vs tools/run-times + Makefile); -02-1/-03-1 (stack, Makefile, deploy vs tests/acceptance); -02-2/-02-3/-03-2 (separate `deploy/dev/*`, separate Dockerfiles, `tools/compose-check` + one Makefile hunk owned by -03-2 alone in that wave); -02-4/-03-3 (reports and stack README vs sets/common). `Makefile` is therefore edited by one brief at a time in each wave; pull requests of the same wave merge one at a time and the next rebases.

Pull requests: `task/T-I6-01` -> `integration/i6`, then `task/T-I6-02`, `task/T-I6-03` (each after green CI, AGENTS rule 12). Sub-branches are merged into the task branch by the lead locally. Records go to `records/i6`.

## Model choice

opus where the work is stateful or touches shared runtime code (traps and nested blocks in the runner; the dev environment's guards and the whole stack; the kind of every test; the dev run), sonnet for a tool with a fixed format, a per-language file set, a mutated-copy test. Reassign to a stronger model if a result fails verification twice (AGENTS.md).

## Traceability

| Requirement | Brief | | Requirement | Brief |
| --- | --- | --- | --- | --- |
| R7.1, R7.2, R7.3, R7.4 | T-I6-01-1 | | R6.1, R6.5 | T-I6-02-1 (guards), -4 (checks) |
| R7.5 | T-I6-01-3 | | R6.2 | T-I6-02-1, -4 (AC-I6-17) |
| R7.6, R7.7, R7.8 | T-I6-01-2 | | R6.3 | T-I6-02-1 (variable), -2, -3, -4 (AC-I6-09) |
| R7.9 | decision: not made, data in the summary (T-I6-04) | | R6.4 | T-I6-02-2, -3 (+ -4 check) |
| the real runs AC-I6-01 .. 05, NC-I6-01, 02 | T-I6-01-4 | | R6.6, R6.7 | T-I6-02-1 .. -3 (+ -4 AC-I6-11) |
| AC-I6-06 on a real CI run | T-I6-01-3 (sample), T-I6-01-4 (PR run) | | R6.9 | T-I6-03-1 |
| CATALOG rows AC/NC-I6-01 .. 17 | T-I6-01-1 (all, mode `gate`); each brief refines its own; AC-I6-16 refined by the lead | | R6.10 | T-I6-03-2 |
| | | | R6.11 | T-I6-03-3 |
| | | | R6.12, R6.13 | T-I6-03-4 |
| AC-I6-16 | T-I6-04 (lead) | | the owner-facing list of rows marked `prod`/`dev`/unclear | T-I6-03-1 report, T-I6-04 summary |

## Checklist (design-i6, "Planning duty of the lead", item 5)

- Every requirement maps to a brief or a recorded decision: **yes**, "Traceability" (R7.9 is the recorded decision not to decide).
- No two parallel briefs share a path: **yes**, "Order table" and the paragraph under it.
- Every brief is complete and fits one context: **yes**, `plans/briefs/T-I6-0*-*.md`; the largest (-01-1, -03-1) are the ones the lead watches; each hands back at 200k tokens with a summary and is continued by a fresh worker.
- Every heavy job has a log path and a place in the sequence: **yes**, "Order table" (log dir column), one at a time (D-082 item 5, `make usage-check` and `df` before each start).
- Every new id has a responsible brief for its `CATALOG.md` row: **yes**, F1: T-I6-01-1 adds all, later briefs refine; AC-I6-16 by the lead.
- "How to check" read for owner-consent actions and cache dependence: **yes**. No check needs `docker builder prune` or image deletion. AC-I6-15 ("block `build of images` is a cache hit") depends on the cache of the permanent dev image that the dev stack built first: T-I6-03-4 builds it by `dev-up` before the run (a dependency, not a prune). AC-I6-16 compares with a build of `main` "without clearing any cache": T-I6-04 builds both on the same builder, one after the other, uses `--provenance=false` (i5 finding 6). **Disk (9.4 GB free)**: if a build does not fit, the lead asks the owner before removing any image.
- Who reviews the substance of each result: **yes**, the lead for the runner traps and the journal semantics (T-I6-01-1), the guards and the overlay limits (T-I6-02-1, AC-I6-11), the list of `prod`/`dev`/unclear rows (T-I6-03-1); the verifying agent repeats the commands only (AGENTS.md "Economy" item 5).

## Steps
- [x] 1. Collector (`LOAD_TAG=i6`), monitor, usage monitor, `records/i6`, findings and push log - done 2026-12-06
- [x] 2. Plan, order, traceability, checklist - done 2026-12-06
- [x] 3. Briefs of T-I6-01 (-1 .. -4, V) and of TD-6 (15 files) - done 2026-12-06; TD-6 briefs carry the note to re-read them against the merged T-I6-01
- [x] 4. State file `i6-build-state.md`; push `records/i6` - done 2026-12-06
- [x] 5. Fresh session from the state file; T-I6-01 .. 03 done and verified - done 2026-12-06
- [x] 6. T-I6-04: AC-I6-16 (2), set run and dev run of strategy-outcomes, AC-I6-06, reports - done 2026-12-06
- [x] 7. Owner acceptance; records and code merged into main (PR #86); cleanup of temporary data (finding 18) - done 2026-12-06

## Deviations
- The selftest pattern of finding 10 was fixed by the lead itself (PR #85, one line, no brief, no worker) at the owner's request.
- Cleanup of images and cache: nothing removed (no dangling or iteration-only images; the cache cannot be separated into reusable and not).
