# Plan lead-i5
Agent: lead, Claude Sonnet 5.5   Started: 2026-12-05   Branch: integration/i5

## Context collected

Read: `AGENTS.md`, `docs/design-i5.md` (all), `docs/acceptance-i5.md` (checks), `tasks/T-I5-00 .. 04`.
Code read (by section): `Makefile` (lines 28-48, 85-96, 155-240, 300-365), `deploy/compose.yaml` (the `build:` blocks),
`.github/workflows/ci.yaml` (all), `services/*/Dockerfile` and `services/*/dev/Dockerfile` (all six), `tests/acceptance/
selection.yaml`, `select.py`, `acceptance/selection.py` (outline), `tools/dev/lint.sh`, `test.sh`, `tools/usage-limit/`
(layout), `tools/check-boundaries/README.md`.

State at start: branch `integration/i5` clean at c287d39 (package 1.3.0); no i5 plan, state, briefs or reports existed.
Host: load 0.45, 13 GB free disk, 5.9 GB RAM, usage 17 %. `~/.claude/dev-monitoring/` does not exist yet.

Memory note applied this session (owner): the "load below 3" wish is withdrawn; the rule is D-082 only (<= 5, with the
time allowances), enforced by the monitor once TD-4 exists.

### Facts that differ from, or are missing in, the task text

| # | Fact | Effect |
| --- | --- | --- |
| F1 (RESOLVED by the owner 2026-12-05: the two scripts are in the Allowed paths) | `tools/dev/lint.sh` / `test.sh` run a fixed list of tools; neither is in the Allowed paths of T-I5-02 or T-I5-03 | **CR-T-I5-00-1** (recommended: option 1, add one name each). Workers do not edit the scripts until it is answered |
| F2 | Makefile `RUN_DEV` (line 39) tests `[ -f <unit>/dev/Dockerfile ]` before running a check | Must change in T-I5-01 (part of "what the image rules need"): the test becomes "the unit has `dev/<script>.sh`" and the build goes through `IMAGE_BUILD_ARGS`. `tools` keeps `tools/dev/Dockerfile` |
| F3 | `IMAGE_DOCKERFILE` (line 332) maps every `dev-*` to `<context>/dev/Dockerfile` | Services -> `<context>/Dockerfile --target dev`; `dev-tools` -> `tools/dev/Dockerfile`, no target |
| F4 | `services/market-data/dev/integration-stack.sh:56` and `services/strategy-execution/dev/integration-demo.sh:40` run `docker build -f .../dev/Dockerfile` | Listed in Allowed paths ("scripts that name the old Dockerfile path"); must add `--target dev` |
| F5 | The comments of `strategy-management/Dockerfile` and `strategy-outcomes/Dockerfile` (line 2) name `dev/Dockerfile` | Rewritten with the file |
| F6 | `tests/acceptance` container mounts the repository read-only at `/repo`; the reader of TD-5 lives in `tools/elements/` | The reader is reachable through `/repo/tools/elements` with `PYTHONPATH`; a change of `tests/acceptance/Dockerfile` is probably not needed (the report says) |
| F7 | `selection.yaml` has `{set}` patterns and `service_sets` / `system_set` vocabulary; `acceptance/selection.py` (256 lines) parses it | TD-5 worker decides: keep the vocabulary only, or remove the file; the report says which |
| F8 | CI today classifies docs-only inline (`grep -vE`), runs `make contracts`, `make lint`, `make test`, `make compose-check`, `make audit` as whole steps | TD-5 replaces the classification by the reader and the steps by planned ones |
| F9 | Disk: 13 GB free; a baseline plus a new image per service is several GB | Baseline images are removed after their data is recorded; the disk is logged per heavy job |

## Requirements, current state, target, split, verification, risks

### TD-3 (T-I5-01): one Dockerfile per service, targets `dev` and `prod`

Requirements: R3.1 one `Dockerfile` with `base`, `dev`, `prod` (last), `dev/Dockerfile` removed (design-i5 TD-3 item 1);
R3.2 image names unchanged (item 2); R3.3 Compose builds `prod`, Makefile builds `dev` (item 3); R3.4 layer order kept
(item 4); R3.5 shared stage cached between targets (item 5); R3.6 CI builds `dev` only, no `prod` named in CI or in the
Makefile targets CI uses (item 6, D-080 item 4); R3.7 dependency storage unchanged (item 7); R3.8 README toolchain sections
(item 8); R3.9 baseline of AC-I5-05 recorded before changes (task deliverable 4); R3.10 report with stages, `base`
contents, build times, CI run cold and re-run (deliverable 5).

Current: six `Dockerfile` (15-35 lines) + six `dev/Dockerfile` (7-11 lines), see F2-F5. PHP: both files repeat the
`frankenphp` image and the `install-php-extensions` line. Go: prod `golang` build + `alpine`; dev `golang` + golangci-lint,
CGO on, race-built std. Python: both `python:3.12.16-slim`, venv, different requirements. Node: both
`node:22.23.5-bookworm-slim`; dev installs into `/node_modules` (root), prod into `/app`.

Target: per service `FROM <image> AS base` (image version, extensions or system packages both need) -> `dev` ->
(prod build stages) -> `prod`. `base` is the first stage; `dev` is a sibling of the prod build stages, so `--target dev`
builds only `base` and `dev`. Compose: `target: prod` on the six services only.

Split (one branch `task/T-I5-01`, sequential, one pull request; the sub-briefs have disjoint write sets):
- T-I5-01-1: `strategy-management`, `strategy-outcomes` (PHP): Dockerfiles, removal, README sections, the baseline for these two.
- T-I5-01-2: `market-data`, `strategy-execution`, `gateway`, `web`: same, plus the two scripts of F4.
- T-I5-01-3: wiring (`Makefile` F2/F3, `deploy/compose.yaml`, `ci.yaml` only if needed), AC-I5-01..05 on all six, the pull request,
  CI cold and re-run, `reports/T-I5-01.md`.
- T-I5-01-V: verifier.

Verification (heavy marked H): worker: builds of both targets one at a time (H), layer checks AC-I5-03 and NC-I5-01 (H),
`make lint-<s>`, `test-<s>`, `boundaries` (H: lint and test of Go and PHP), image comparison (H), CI run. Verifier repeats the V items.
Logs: `/tmp/ta-i5/<brief>/<step>.log`; the lead creates the directory when it starts the worker.

Risks: (1) the `dev` image differs from today in a tool version or a path (found by the comparison; the worker lists each
difference); (2) `prod` last stage changes the image of `docker build` without `--target` (checked by the id comparison);
(3) `integration-*.sh` still use the old path (grep before the report); (4) disk (F9); (5) a PECL download fails in CI
(the cause of 2026-11-27): handled as D-069, not a code defect.

### TD-4 (T-I5-02): load collector and monitor

Requirements: R4.1 the rule D-082 (item 1); R4.2 collector, one process, 10-15 s rows, columns
`time,load1,mem_available_kib,mem_total_kib,swap_used_kib`, start/stop/status targets, a second start does nothing and says so,
not installed as a system service, standard library only (item 2); R4.3 files outside git in `LOAD_MONITOR_DIR`
(default `~/.claude/dev-monitoring/`), name `load-<date>-<tag>.csv`, new file on a new tag or a new day after a stop,
`cleanup-request.txt` for files older than one month, never deletes (item 3); R4.4 monitor `make load-wait-critical`, exit codes
0/1/3/4, variables `LOAD_WARN`, `LOAD_WARN_S`, `LOAD_HIGH`, `LOAD_HIGH_S`, `LOAD_MEM_S`, `LOAD_SAMPLE_S`,
`LOAD_MEM_FULL_PERCENT` (default 2), one start line, ends once (item 4); R4.5 the message names the agents' five heaviest
processes and containers, by `LOAD_AGENT_ROOTS` and the `ta-` project rule, with the stated fallback (item 5); R4.6 rules for
agents are in `AGENTS.md`, README agrees (item 6); R4.7 unit tests on synthetic CSV, run by `make test-tools`, README (item 7).

Current: nothing exists. Model: `tools/usage-limit/` (a `usage-limit` shell wrapper running `python3 -m usage_limit` on the host,
package with `cli`, `policy`, `ports`, `host`, `watch`; tests in `tests/`; Makefile targets at lines 217-232 with their own `timeout`).

Target: `tools/load-monitor/` with the same layout; Makefile targets `load-collector-start`, `load-collector-stop`,
`load-collector-status`, `load-wait-critical` (own `timeout` 22200 like `usage-wait-stop`; exit 3 after six hours).

Split: one worker, T-I5-02-1 (two small modules and one README fit one context), then T-I5-02-V.
Verification: `make lint-tools`, `make test-tools` (F1: until CR-T-I5-00-1 is answered, the tool's own tests run through
`docker run` of the `dev-tools` image), AC-I5-06..09, NC-I5-02. The 60-second collector run is a light manual run.
Risks: attribution of load to agents on this machine (processes by cwd under `/proc/<pid>/cwd`, containers by Compose labels:
best effort; README states the limit); `/proc` fields; clock injection for the day-change test.

### TD-5 (T-I5-03): boundaries by service, list of project elements, CI and selection

Requirements: R5.1 `make boundaries-<service>`, `make boundaries` runs them in turn, unknown name exit 2 with the list (item 1);
R5.2 one list, standard-library readable (TOML suggested), first match wins, fields: paths, checks (`lint`, `test`,
`boundaries`), image, acceptance sets, `contracts`, `compose-check` (item 2); R5.3 reader in `tools/elements/`,
`make elements-plan BASE=<ref>` (item 3); R5.4 initial content table of item 4, every unfixed entry recorded in the report;
R5.5 CI reads the list: planned images and checks, docs-only green with the D-064 line, push to `main`/`integration/**`
builds every image and runs no check, audit rule unchanged, `ci-image-names` stays full, no retry (item 5); R5.6 `select.py`,
`make acceptance*` keep commands and output, the AC-I4-04 table updated, `CATALOG.md` unchanged (item 6); R5.7 reader tests
(item 7); R5.8 scratch pull requests of AC-I5-12 listed with run ids (task deliverable 6).

Current: `boundaries` (Makefile line 91) runs the checker on `services`; `selection.yaml` holds the path rules; CI classifies by
`grep` and runs whole-repository steps (F8).

Target: `tools/elements/elements.toml` (name suggested) + reader; `selection.yaml` reduced to the vocabulary or removed (F7);
`ci.yaml` with a planning step whose output drives the build, check and skip conditions.

Split (branch `task/T-I5-03`, one pull request, sequential because each part reads the previous):
- T-I5-03-1: `boundaries-*` and the list with the reader and its tests, `make elements-plan`.
- T-I5-03-2: `select.py` / `acceptance/selection.py` read the list; `selftest` table updated (AC-I5-11).
- T-I5-03-3: CI reads the list; scratch pull requests AC-I5-12 and NC-I5-04; `reports/T-I5-03.md`. Starts after T-I5-01 is merged
  (constraint 3).
- T-I5-03-V: verifier.
Verification: `make lint-tools`, `make test-tools`, `make acceptance-selftest`, AC-I5-10, AC-I5-11, NC-I5-03; the scratch pull
requests (CI cloud time, not host load). No acceptance set (D-083 item 6).
Risks: a CI condition silently skipping everything (NC-I5-04 is the guard); `contracts/**` scratch file must never be merged;
the selection keeps the AC-I4-06 catalog check; two parallel Makefile edits (merge order below).

## Order, parallel sets, write sets

| Brief | Depends on | Parallel with | Write set | Heavy jobs | Logs |
| --- | --- | --- | --- | --- | --- |
| T-I5-02-1 (TD-4 worker) | - | T-I5-03-1 | `tools/load-monitor/**`, `Makefile` (new targets, `.PHONY`), `tools/README.md`, `plans/T-I5-02-1.md`, `reports/T-I5-02.md` | `make test-tools` (tools image, light) | `/tmp/ta-i5/T-I5-02-1/` |
| T-I5-03-1 (list, reader, boundaries) | - | T-I5-02-1 | `tools/elements/**`, `Makefile` (`boundaries-*`, `elements-plan`), `plans/T-I5-03-1.md` | `make test-tools` (light), `boundaries` (light) | `/tmp/ta-i5/T-I5-03-1/` |
| T-I5-02-V, T-I5-03-V (not before 03-2/03-3) | the worker | - | `plans/<id>.md` only | repeat | own |
| T-I5-01-1 (PHP) | T-I5-02 merged (collector running) | - | `services/strategy-management/{Dockerfile,dev/Dockerfile,README.md}`, same for `strategy-outcomes`, plan | builds (H), baseline (H) | `/tmp/ta-i5/T-I5-01-1/` |
| T-I5-01-2 (other four) | T-I5-01-1 (heavy jobs one at a time) | - | the same files for the four services; `services/market-data/dev/integration-stack.sh`, `services/strategy-execution/dev/integration-demo.sh`; plan | builds (H), baseline (H) | `/tmp/ta-i5/T-I5-01-2/` |
| T-I5-01-3 (wiring, CI, report) | T-I5-01-1, 01-2 | - | `Makefile` (image rules, `RUN_DEV`), `deploy/compose.yaml` (`build.target` only), `.github/workflows/ci.yaml` only if needed, `reports/T-I5-01.md`, plan | AC-I5-01..05 (H) | `/tmp/ta-i5/T-I5-01-3/` |
| T-I5-01-V | 01-3 | - | plan only | AC-I5-01..05 V items (H) | own |
| T-I5-03-2 (selection reads list) | T-I5-03-1 merged-in on its branch | T-I5-01-* | `tests/acceptance/{selection.yaml,select.py,selftest/**,Dockerfile (only if needed)}`, `tests/acceptance/acceptance/selection.py`, `Makefile` (acceptance targets only if needed), plan | `make acceptance-selftest` (light) | `/tmp/ta-i5/T-I5-03-2/` |
| T-I5-03-3 (CI) | T-I5-01 merged, T-I5-03-2 | - | `.github/workflows/ci.yaml`, `Makefile` (CI-called targets), `reports/T-I5-03.md`, plan | scratch PR runs (cloud) | CI run ids in the report |

Sets: **Set A** (start together): T-I5-02-1, T-I5-03-1, both light. **Set B**: T-I5-01-1 -> 01-2 -> 01-3 (heavy, strictly one
at a time), 03-2 may run next to them (light). **Set C**: 03-3 after T-I5-01 is merged. Then verifiers, then T-I5-04.
Parallel briefs share no path: A: `tools/load-monitor/**` vs `tools/elements/**`; both touch `Makefile` in different regions: allowed
only because their pull requests are merged one at a time (constraint 2); T-I5-02 first, then T-I5-03-1 rebases.
Pull requests: PR-02 (task/T-I5-02), PR-01 (task/T-I5-01), PR-03 (task/T-I5-03): merge order PR-02, PR-01, PR-03; each only after
green CI (rule 12). Constraint 4 (selection after the acceptance runs of TD-3): holds trivially, this iteration runs no set;
recorded.
Constraint 5: TD-4 first, so the collector records the rest. Constraint 7: the worker of a tool writes its tests; verifiers did not.

Models (AGENTS.md, "Orchestration"): T-I5-01-1 opus (two multi-stage PHP files, extension compile cache is the CI failure of
2026-11-27); T-I5-01-2 sonnet (four simple Dockerfiles, a pattern fixed by 01-1); T-I5-01-3 opus (Makefile image rules and
Compose, the comparison needs judgment); T-I5-02-1 sonnet (standard, a model exists in `usage-limit`); T-I5-03-1 sonnet;
T-I5-03-2 sonnet; T-I5-03-3 opus (CI logic with a silent-skip risk, NC-I5-04); verifiers sonnet (mechanical, small context).
A result failing verification twice goes to a more capable model.

## Traceability

| Requirement | Brief |
| --- | --- |
| R3.1, R3.4, R3.5, R3.7, R3.9 (PHP) | T-I5-01-1 |
| R3.1, R3.4, R3.5, R3.7, R3.9, F4 (four services) | T-I5-01-2 |
| R3.2, R3.3, R3.6, R3.10, F2, F3, AC-I5-01..05 | T-I5-01-3 |
| R3.8 | T-I5-01-1, T-I5-01-2 |
| R4.1-R4.7 | T-I5-02-1 (CSV format and exit codes fixed in the brief) |
| F1 (lint/test lists) | CR-T-I5-00-1, then T-I5-02-1 / T-I5-03-1 |
| R5.1, R5.2, R5.3, R5.4, R5.7 | T-I5-03-1 |
| R5.6, F6, F7 | T-I5-03-2 |
| R5.5, R5.8, AC-I5-12, NC-I5-04 | T-I5-03-3 |
| AC-I5-13, iteration report | T-I5-04 (lead) |
| Constraint 4 | recorded: no acceptance run this iteration |

## Verification plan of the iteration

Each worker: the commands of its task (`make lint-<unit>`, `make test-<unit>`, boundaries, builds). Verifier: repeats the V
items, logs under its own `/tmp/ta-i5/<id>-V/`. Lead: reads the reports and the substance (Dockerfile stages, Makefile rules,
the elements table, CI conditions). Integration: AC-I5-13 only. Heavy jobs run one at a time; the monitor (once built) ends the
wait on a critical load; the usage commands run before each worker start.

## Checklist of design-i5 "Planning duty", item 5

- Every requirement maps to a brief or a recorded decision: yes, "Traceability".
- No two parallel briefs share a path: yes, Set A shares only `Makefile` regions, merged one at a time (the task text allows it).
- Every brief complete and within one context: yes, see the briefs; TD-3 and TD-5 are split into three each along natural borders.
- Every heavy job has a log path and a place in the sequence: yes, the order table.
- Acceptance runs are those of "Which checks run when": yes, none of the sets; the checks are the tool and image checks.
- Who reviews the substance: the lead, for each result (the Dockerfile stages, `RUN_DEV`/`IMAGE_*` rules, the elements table, `ci.yaml`
  conditions, the monitor's rules); the owner for CR-T-I5-00-1 and for the final acceptance.

## Deviations

- TD-3 and TD-5 sub-briefs ran on one branch each (`task/T-I5-01`, `task/T-I5-03`) because one task is one branch and one pull request.
- CR-T-I5-00-1 and CR-T-I5-03-1 resolved by the owner; paths added to the tasks (see `reports/i5-summary.md`).
- A fix round for T-I5-02 (monitor listed itself) before the merge.
- T-I5-01-3 and T-I5-01-V lost time on wait loops that could not end (`reports/i5-findings.md`, 8 and 14).
- Two additions by the owner during the iteration: T-I5-05 (`tools/wait`) and T-I5-06 (a push warms only the changed images), each with its task file, brief, worker, verifier and pull request.
- Status: all steps of the plan are done; the owner accepted the iteration on 2026-12-05; the code and the records are merged into `main` by a pull request.
