# Iteration 6 summary
Lead: Claude Sonnet 5.5. Date: 2026-12-06. Status: all work DONE and verified; waiting for the owner's acceptance.

## Result by task
| Task | Result | Merge | Push CI |
| --- | --- | --- | --- |
| T-I6-01 time blocks of runs (TD-7) | AC-I6-01..06, NC-I6-01, 02 pass; verifier PASS | PR #82 = 87e431e | 47656041198 green |
| T-I6-02 dev environment (TD-6, stack) | AC-I6-07..11, 17, NC-I6-03 pass; verifier PASS | PR #83 = f9be894 | 47671076778 green |
| T-I6-03 service-level sets and checks | AC-I6-12..15, NC-I6-04, 05 pass; verifier PASS | PR #84 = 1dbb54a | 47673462795 green |
| T-I6-04b selftest pattern (finding 10, owner request) | pattern widened, negative and real check pass | PR #85 = f48437d | 47680916862 green |
| T-I6-04 integration (lead) | AC-I6-16 and the real runs below pass | none (records only) | n/a |

## T-I6-04 checks on the integrated code (`integration/i6` = 1dbb54a; the selftest fix PR #85 came after the runs and changes tests only)
| Id | Result | Evidence |
| --- | --- | --- |
| AC-I6-16 (1) | pass: `git diff origin/main origin/integration/i6 -- deploy/compose.yaml deploy/.env.example` empty; Dockerfiles only gained stages (59 insertions, no removed line) | state file |
| AC-I6-16 (2) | pass: six prod images built from main and integration/i6 on the same builder, no cache cleared; the eight `Config` fields identical for market-data, strategy-execution, strategy-management, gateway, web, strategy-outcomes; `make ci-image-names` identical | /tmp/ta-i6/04/{main,int}-*.json, build-*.log |
| AC-I6-01..05 | pass: `make acceptance-set SET=strategy-outcomes` PASS 267 s, 10 checks; every begin has an end; unaccounted 0.9 %; durations for all 10 checks; run-times with LOAD=1 gives load and memory per block | /tmp/ta-i6/04/set-so.log, run-times*.txt |
| AC-I6-06 | pass: `make ci-times RUN=47673462795` exit 0, 36 rows | /tmp/ta-i6/04/ci-times.csv |
| AC-I6-15 | pass: `dev-up SERVICES=strategy-outcomes`, `acceptance-dev SERVICE=strategy-outcomes` PASS 177 s, 7 checks, image-build 5.3 s (cache hit), no prod check, `dev-down` exit 0; no leftover containers, `wait-for sweep` clean | /tmp/ta-i6/04/dev-*.log |

CI failures and re-runs: none. Time and load: `reports/i6-resources.md`. Cases found: `reports/i6-findings.md` (16 rows).

## Open for the owner
- Finding 15: a one-minute stall of the whole host during the set run (peak load 12.58 in the first row after it); cause is the host, not the code; the owner may read the kernel log for 17:15-17:17 UTC (the agent cannot).
- Findings 11, 13, 17, 18 are for the documentation repository (it takes them from `main`; nothing is sent): tech debt of the log line, the AC-I3-02 split, the wording of AGENTS.md about messages to the documentation session, the end-of-iteration cleanup rule.
- Acceptance of the iteration, then merge of `records/i6` into `main`.
