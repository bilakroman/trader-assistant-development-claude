# Iteration 5: findings for the iteration results
Collected by the lead during the iteration; copied into `reports/i5-summary.md` ("open items", "refinements") at the end. The documentation repository
takes them from the results; no separate message is sent for each (owner, 2026-12-05).

| # | Case | Where found | What happened | Resolution / action | For the documentation repository |
| --- | --- | --- | --- | --- | --- |
| 1 | Tool lists outside allowed paths | T-I5-00 | `tools/dev/lint.sh`, `test.sh` list tools by name; T-I5-02/03 did not allow editing them (CR-T-I5-00-1) | Owner: option 1, paths added to the tasks | Tasks that add a tool must list the two scripts |
| 2 | Paths missing from T-I5-01 | T-I5-00 | `RUN_DEV` condition and two `integration-*.sh` scripts name the old Dockerfile path | Named in the task's allowed paths (owner, same decision) | Same |
| 3 | `CATALOG.md` has no AC-I5 / NC-I5 rows | T-I5-03-2 | `make acceptance-selftest` (AC-I4-06) fails on a clean integration branch: package 1.3.0 brought `docs/acceptance-i5.md` without catalog rows (CR-T-I5-03-1) | Owner: option 1, T-I5-03 adds the rows | Each package with a new `acceptance-iN.md` must carry its `CATALOG.md` rows; carry the rows added here into the next package |
| 4 | `make` hides the exit code of the wait targets | T-I5-02-V | A failing recipe gives exit 2; the real code (3, 4, 1) is only in `Error N` and the message; same for `usage-wait-*` | README of load-monitor says so | `AGENTS.md` ("Host load", "Usage limits") speaks of exit 3 and 4 of the make targets: read them from the message or call the wrapper |
| 5 | The monitor listed itself as the heaviest agent process | T-I5-02-V | cwd under the agent roots | Fixed (869b06d): own pid and ancestors excluded | none |
| 6 | Image id of `prod` differs from the no-target build | T-I5-01-1, -2, -3 | containerd image store adds a BuildKit provenance attestation naming the target | Compare with `--provenance=false` (AC-I5-01) | State it in the wording of AC-I5-01 |
| 7 | "Clean builder" of AC-I5-03 | T-I5-01-1, -2 | `docker builder prune` would delete every project's cache (no owner consent) | First `dev` build with `--no-cache` | Wording of AC-I5-03 |
| 8 | Wait loop on an invalid field | T-I5-01-3 | `gh run view --json attempt` does not exist; the loop waited 57 minutes for a finished run | Stopped by the lead; briefs corrected: `gh api .../runs/<id> --jq .run_attempt` | Rule 1 of "Context economy" allows loops; add: check the query itself once before a long wait |
| 9 | `check-boundaries` did not know PHP services | T-I5-03-1 | `boundaries-strategy-management` scanned its sub-directories as services | `composer.json` added to the service markers in `tools/check-boundaries/boundaries/cli.py` (+test) | none |
| 10 | `elements.toml` precedence | T-I5-03-1 | `contracts/**` and `deploy/**` before `documentation`, so `contracts/streams.md` selects every unit (AC-I5-11) | Recorded in `plans/T-I5-03-1.md` | Item 4 of TD-5 lists documentation first; the order is the reverse for these two |
| 11 | `selection.yaml` removed | T-I5-03-2 | Vocabulary moved to `elements.toml [vocabulary]` | Report of T-I5-03 | AC-I5-11 wording "holds no path rule" is met by removal |
| 12 | mypy of the acceptance lint cannot see `tools/elements` | T-I5-03-2 | `run-set.sh` mounts only `tests/acceptance` for `lint.sh` | `ignore_missing_imports` for `plan_elements` in `tests/acceptance/pyproject.toml` | Decide whether the runners should mount the reader |
| 13 | `dev` image file lists differ in 6 apk paths | T-I5-01-1 | fresh `--no-cache` build took newer Alpine packages | Explained, no effect on running | none |
| 14 | Self-matching wait loops left by a verifier | T-I5-01-V | Two background loops `until ! pgrep -f layers.sh` never ended: `pgrep -f` matches the loop's own command line; they ran ~30 min after the report and the agent showed "waiting on its own background work" | Killed by pid by the lead | Rule 1 of "Context economy": a wait must not poll for a process by a pattern that its own command line contains; a worker ends its own background commands before its final report |

Time lost: about one hour of a worker waiting (item 8). CI failures and manual re-runs: see `i5-build-state.md`.
