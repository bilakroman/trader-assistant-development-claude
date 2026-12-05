# Iteration 5: summary

Package 1.3.0 (documentation commit c287d39). Branch `integration/i5`, integrated head 5f5ccb5 (all three pull requests merged). Lead: Claude Sonnet 5.5.
2026-12-05. Status: finished by the lead; waiting for the owner's acceptance (records are merged into `main` after it).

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

## CI failures and manual re-runs (D-069)

No CI failure of code. One run cancelled by concurrency (47530973893, PR 71: the worker pushed a fix). One manual re-run of an unchanged commit prescribed by AC-I5-04 / AC-I4-17 (47538260714 attempt 2, green); one more on the
scratch pull request (a) (47549548660 attempt 2, green). The intended failure of NC-I5-04 (47549563808). No automatic retry was added.

## Change requests

| CR | Subject | Resolution |
| --- | --- | --- |
| CR-T-I5-00-1 | `tools/dev/lint.sh`, `test.sh` outside the allowed paths of T-I5-02 and T-I5-03 | owner, 2026-12-05: option 1 (paths added; the same decision named the two `integration-*.sh` scripts and `RUN_DEV` in T-I5-01) |
| CR-T-I5-03-1 | `tests/acceptance/CATALOG.md` has no rows for AC-I5 / NC-I5 (package 1.3.0) | owner, 2026-12-05: option 1 (T-I5-03 adds the rows) |

## Findings for the documentation repository

`reports/i5-findings.md` (16 cases): paths missing from tasks, the catalog rows missing from the package, the exit code of `make`, the provenance attestation that changes the image id, the "clean builder" wording,
loops that waited on an invalid field or on their own command line (about one and a half hours of workers' time in total), the cold cache of scratch pull requests, the audit images built on every code change.

## Deviations and substitutions

Collected from the reports: `check-boundaries` knows `composer.json` as a service marker (needed by the PHP services); `contracts/**` and `deploy/**` before `documentation` in the list; the mypy override for
`plan_elements` in `tests/acceptance/pyproject.toml`; `--no-cache` instead of `docker builder prune` for "a clean builder"; image ids compared with `--provenance=false`.

## Open items

- The owner's acceptance of the iteration; then the records (`reports/i5-*`, state file, plans) are merged into `main`.
- The AC-I5 rows of `CATALOG.md` and the finding list go to the documentation repository with the results.
- Decide whether the acceptance runners should mount `tools/elements` (finding 12) and whether AC-I5-12 should name the warm cache (finding 15).
- Disk: 7.9 GB free after the builds; the images of both targets of the six services stay (not deleted without the owner's consent).
