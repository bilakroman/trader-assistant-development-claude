# T-I1-08 Defect fixes, hardening review and iteration report

Complexity: design
Depends on: T-I1-07

## Goal

All acceptance checks pass, the minimum security requirements of iteration 1
hold, and the iteration report exists.

## Allowed paths

`services/**`, `deploy/**`, `tools/**`, `Makefile`, `reports/**`. Not
`tests/acceptance/**`.

## Deliverables

1. Fixes for every defect reported by T-I1-07.
2. Review against `AGENTS.md` hard rules for the whole repository: boundary
   check, pinned versions and lock files, non-root containers, no secrets
   (run a secret scanner), no Docker socket, no unused dependencies, no
   commented-out code, logs are JSON lines with the required fields.
3. Dependency vulnerability scan of each service's lock file; findings of high
   or critical severity are fixed or listed with a justification.
4. `reports/i1-resources.md` from `make measure` after 5 minutes of running.
5. `reports/i1-summary.md` as described in `docs/acceptance.md`.

## Verification

- `make lint`, `make test`, `make contracts`, `make acceptance` all exit 0 on
  the target laptop, from a clean `make clean && make up`.
- `reports/i1-summary.md` lists every check with its result and every
  substitution and deviation from the task reports.
