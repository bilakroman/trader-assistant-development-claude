# T-I2-11 Defect fixes, hardening review and iteration report

Complexity: design
Depends on: T-I2-10

## Goal

Every check passes from a clean state, the hardening rules hold, and the
iteration report is complete.

## Allowed paths

Any non-protected path, for defect fixes and the report. Each fix is listed.

## Deliverables

1. Fixes for every defect found by T-I2-10 or by this review.
2. Hardening review, as in iteration 1, extended by: secrets only from files,
   no secret in logs (search Loki for the test secrets), database and broker
   accounts least-privilege, `make audit` clean, migrations not edited after
   merge, `no-new-privileges` and non-root everywhere.
3. `reports/i2-resources.md` (AC-I2-15) compared with iteration 1.
4. `reports/i2-summary.md` as described in `docs/acceptance.md`, including the
   CPU picture on the target laptop and recommendations for the MVP package.

## Verification

- From a clean state: `make clean`, `make secrets`, `make up`, `make lint`
  (stack stopped), `make test`, `make contracts`, `make audit`,
  `make acceptance` all exit 0, run by the lead.
- The owner confirms AC-I2-18.
