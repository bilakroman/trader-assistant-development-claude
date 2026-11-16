# T-I2-10 Acceptance tests

Complexity: standard
Depends on: T-I2-09
Given to an agent that did not implement T-I2-03 .. T-I2-08.

## Goal

Automated checks of `docs/acceptance.md` for iteration 2, next to the
iteration 1 checks, derived from the acceptance document and the contracts,
not from the implementation.

## Allowed paths

`tests/acceptance/**`, `Makefile` (the `acceptance` target and its helpers
only).

## Deliverables

1. Every AC-I2 check except AC-I2-16 and AC-I2-18, and every NC-I2 check,
   each reporting PASS or FAIL with its duration.
2. The login and run-start steps for the iteration 1 checks (AC-I2-17)
   without changing their assertions.
3. Throwaway account and secrets for the test stack; the owner's secrets are
   never read.
4. A summary table printed at the end and written to
   `reports/acceptance-last-run.md`.

## Verification

- Three consecutive full runs of `make acceptance` on the target laptop pass.
- A deliberately broken build (for example markers of an older run drawn after a new start, or
  a missing 401) makes the corresponding check fail; describe the two
  experiments in the report.
