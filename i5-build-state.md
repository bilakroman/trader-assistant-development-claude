# Iteration 5 build state
Lead: Claude Sonnet 5.5   Branch: integration/i5   Updated: 2026-12-05

## Order
Set A (light, together): T-I5-02-1 (sonnet), T-I5-03-1 (sonnet) -> verifier T-I5-02-V -> merge PR task/T-I5-02 -> start collector (`make load-collector-start`, `LOAD_TAG=i5`) and `make load-wait-critical` (background).
Set B (heavy, one at a time): T-I5-01-1 (opus) -> T-I5-01-2 (sonnet) -> T-I5-01-3 (opus) -> T-I5-01-V -> merge PR task/T-I5-01. T-I5-03-2 (sonnet, light) may run beside them.
Set C: T-I5-03-3 (opus, after T-I5-01 merged) -> T-I5-03-V -> merge PR task/T-I5-03. Then T-I5-04 (lead).
Merge order of pull requests: task/T-I5-02, task/T-I5-01, task/T-I5-03; each after green CI.
Plan: `plans/lead-i5.md`. Briefs: `plans/briefs/`. Logs: `/tmp/ta-i5/<brief>/` (the lead creates the directory when it starts the worker). Baseline of AC-I5-05: `~/.claude/dev-monitoring/i5-baseline/`.

## Status
| Brief | Status | Branch / PR | Notes |
| --- | --- | --- | --- |
| T-I5-00 | DONE (plan, briefs, state, CR) | integration/i5 | owner reads `plans/lead-i5.md` |
| CR-T-I5-00-1 | RESOLVED by the owner 2026-12-05 (option 1); task files and briefs updated; documentation session to be told | | lint/test tool lists |
| T-I5-02-1 | MERGED (PR 71, CI green after the self-listing fix 869b06d) | task/T-I5-02 | collector started 2026-12-05 (pid 18575, file load-2026-12-05-i5.csv); monitor `make load-wait-critical` in background; make exits 2 for any failure, real code in `Error N` |
| T-I5-03-1 | DONE by worker (e4a9ccd, 47 passed); lead review pending | task/T-I5-03 (no PR yet) | deviations: cli.py of check-boundaries gets `composer.json` marker (+test); package `plan_elements`; contracts/deploy before documentation in elements.toml; git test skipped in dev-tools image (no git) |
| T-I5-02-V | PASSED | | |
| T-I5-01-1 | DONE, lead reviewed (cee619b): stages base/composer/dev/vendor/prod; baselines in ~/.claude/dev-monitoring/i5-baseline/ | task/T-I5-01 | AC-I5-01 id equality needs `--provenance=false` (containerd store adds attestation naming the target) - verifier and T-I5-01-3 compare that way; dev file list differs in 6 apk/openssl/zstd paths (fresh --no-cache apk add), not a Dockerfile effect |
| T-I5-01-2 | DONE, lead reviewed (8d82e51): four Dockerfiles, base holds image (+go mod download / venv / npm env); AC-I5-03, NC-I5-01 pass; differences only timestamps/env order | task/T-I5-01 | |
| T-I5-01-3 | DONE (130afb9), PR 72, CI green cold + manual re-run (run 47538260714, attempt 2, nothing downloaded); MERGED (PR 72, ebaf4d8) | task/T-I5-01, PR 72 | ci.yaml unchanged; lost ~1 h on an invalid `gh run view --json attempt` wait loop (brief of T-I5-03-3 corrected) |
| T-I5-01-V | PASSED (six items; CI run 47538260714 att. 2 and 47544759457 green) | | |
| T-I5-03-2 | DONE (cd207ed): selection.yaml removed; select.py reads elements.toml; CATALOG.md +17 rows (all `gate`); `make acceptance-selftest` 46 passed, lint-tools/test-tools 0; acceptance lint.sh not re-run after the CATALOG rows (lead to re-check at verification) | task/T-I5-03 | CR-T-I5-03-1 resolved |
| T-I5-03-3 | DONE (dc18bbe), PR 78 MERGED (334f55e); (e) run 47554045610 green; scratch PRs 73-77 closed, branches kept | task/T-I5-03, PR 78 | |
| T-I5-03-V | PASSED (7 items) | | |
| T-I5-04 | DONE: AC-I5-13 passed, `reports/T-I5-04.md`, summary and resources final; owner accepted 2026-12-05; PR integration/i5 -> main | integration/i5 | |

Findings for the iteration results: `reports/i5-findings.md` (add every case of this kind there; the documentation repository takes them from the results).

| T-I5-05 | DONE, verified, PR 79 MERGED (push run 47561599377 green) | task/T-I5-05 | `tools/wait` + `AGENT-RULES.md` |
| T-I5-06 | DONE, verified, PR 80 MERGED (push run 47564263797 green); scratch branches integration/scratch-T-I5-06-* kept | task/T-I5-06 | `CI-RULES.md` |

Records of the lead are pushed to `records/i5` (no CI), not to `integration/i5` (owner discussion 2026-12-05, finding 17); merged into `integration/i5` at the end.

## Final (2026-12-05)
Owner's acceptance given. Background processes ended (collector stopped, usage and load monitors ended, `sweep` of 14 agent worktrees: clean). Records and code merged into `main` by the pull request of `integration/i5`.

## Next step
None: the iteration is closed. Iteration 6 starts from `main` with the briefs referencing `tools/wait/AGENT-RULES.md` and `tools/elements/CI-RULES.md`.

## CI failures and manual re-runs (D-069)
| Date | PR | Run id | Failed step | Cause | Action |
| --- | --- | --- | --- | --- | --- |
| 2026-12-05 | PR 72 (87ebe05) | 47538260714 | none (green) | manual re-run of the unchanged commit prescribed by AC-I5-04 / AC-I4-17 | `gh run rerun` by the worker; attempt 2 green, nothing downloaded |

## Disk log
| When | Free | Event |
| --- | --- | --- |
| 2026-12-05 15:20 | 13 GB | start of i5 (load 0.45, usage 17 %) |
| 2026-12-05 ~16:00 | 11 GB | after T-I5-01-1 (ta-i5-new/* images kept for the verifier) |
| 2026-12-05 ~16:45 | 8.6 GB | after T-I5-01-2 (its ta-i5 images removed; the verifier rebuilds from cache) |
