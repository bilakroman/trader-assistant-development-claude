# T-I4-10 Integration, complete run and iteration report

Complexity: design
Depends on: T-I4-06, T-I4-07, T-I4-08, T-I4-09

## Goal

Zero failing automated checks, measurements written, the iteration report
ready for the owner.

## Deliverables

1. Integration: the system set, then `make acceptance BASE=origin/main`; fix
   defects in the owning service (small commits, through task branches).
2. Gate steps: AC-I4-01 (`make audit`, CI log), AC-I4-15 (`make lint`).
3. One `make acceptance-all` from a clean state (D-053 rule 8).
4. `reports/i4-summary.md` and `reports/i4-resources.md` as in
   `acceptance.md`: durations per set against the targets and against
   iteration 3, load and memory per set, the image list before and after
   (with sizes; no deletion), the catalog summary, the lead's view of
   iteration Strategy.
5. Preparation of AC-I4-16: two example changes for `make acceptance-plan`
   (one service; contracts) on a scratch branch that is not merged.

## Verification

- Every automated check of `acceptance-i4.md` and every earlier check in its
  set passes; the owner is asked for AC-I4-16.
- After the owner's acceptance: results recorded as required by `AGENTS.md`,
  "Completing an iteration" (D-063).
