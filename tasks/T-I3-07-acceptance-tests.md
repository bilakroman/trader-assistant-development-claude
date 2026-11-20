# T-I3-07 Acceptance tests

Complexity: standard
Depends on: T-I3-06

## Goal

Implement `acceptance.md` of iteration 3 under `/tests/acceptance`, with the
fixtures and the independent oracle. Given to an agent that did not write the
services.

## Allowed paths

`tests/acceptance/**`, `tests/fixtures/histdata/**`, `tests/run-acceptance*`.

## Deliverables

1. Fixture generator and committed fixture files as described in
   `acceptance.md`.
2. The oracle (M5, M15, H1 with gaps; events of the five strategies).
3. Every automated check AC-I3-01 .. AC-I3-16, AC-I3-18, AC-I3-20 and
   NC-I3-01 .. 08, tagged fast or (R).
4. Updates to iteration 1 and 2 checks that name the timeframe list or the
   history size (only those), each listed in the report.
5. `make acceptance` and `make acceptance-regression` entries; test runs in the
   `ta-test` project only.

## Verification

- The suite runs against the integrated stack: the fast set in about 15
  minutes; failures are reported with the failing assertion, not fixed in
  services (defects go to the lead).
- Running the suite changes nothing in the working project.
