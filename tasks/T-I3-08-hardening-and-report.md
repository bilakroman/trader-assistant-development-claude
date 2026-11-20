# T-I3-08 Defect fixes, hardening review and iteration report

Complexity: design
Depends on: T-I3-07

## Goal

Zero failing automated checks, the real-data smoke done, measurements written,
the iteration report ready for the owner.

## Deliverables

1. Fix defects found by the suite (each in the owning service, small commits).
2. AC-I3-19 on the real files; AC-I3-18 review of the import container and the
   new endpoints.
3. A final full run of `make acceptance` and `make acceptance-regression`
   from clean state, once (D-053 rule 8).
4. `reports/i3-summary.md` and `reports/i3-resources.md` as in `acceptance.md`,
   including: the import time and database size, the CPU load of idle stack,
   active replay and the suite against the D-057 targets, and the lead's view
   of what iteration 4 needs (historical mode placement included).

## Verification

- Every automated check of `acceptance.md` passes; the owner is asked for
  AC-I3-17 only after that.
