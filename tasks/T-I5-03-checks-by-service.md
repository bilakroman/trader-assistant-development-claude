# T-I5-03 TD-5: boundaries by service, the list of project elements, CI and selection from it

Complexity: standard
Depends on: T-I5-00; the CI part after T-I5-01 is merged

## Goal

A change runs the checks of the elements it touches and nothing more: one command checks the boundaries of one
service, and one list of project elements (paths and checks) is read by CI and by the acceptance selection.
Source: TD-5 of `plan.md`, D-083, D-064, D-069, D-076.

## Allowed paths

`tools/elements/**` (new: the list, the reader, tests, `README.md`); `tools/dev/lint.sh` and `tools/dev/test.sh` (only to add `elements` to the list; owner, CR-T-I5-00-1); `tools/check-boundaries/**` only if per-service
use needs it; `Makefile` (`boundaries-*`, `elements-plan`, what CI and the selection call); `.github/workflows/ci.yaml`;
`tests/acceptance/selection.yaml`, `tests/acceptance/select.py`, `tests/acceptance/selftest/**`,
`tests/acceptance/Dockerfile` (only to make the reader reachable), `tests/acceptance/CATALOG.md` (only to add the rows of the ids of `docs/acceptance-i5.md`; owner, CR-T-I5-03-1) - these paths are protected by default and are
listed here on purpose (`AGENTS.md`, rule 2); `plans/<brief ids>.md`, `reports/T-I5-03.md`. Not allowed:
`tests/acceptance/sets/**`, the stubs, the oracle, `services/**`, `deploy/**`.

## Contracts

None. `docs/design-i5.md` ("TD-5", "Which checks run when"), `docs/design-i4.md` ("Selection"),
`docs/acceptance-i4.md` (AC-I4-04, AC-I4-06), the present `tests/acceptance/selection.yaml` and
`.github/workflows/ci.yaml`.

## Deliverables

1. `make boundaries-<service>` for the six services; `make boundaries` runs them in turn; an unknown name exits 2
   with the list.
2. The list of project elements with the initial content of `design.md` (item 4), its reader and `make
   elements-plan BASE=<ref>`; unit tests on the table of examples of AC-I5-11 and NC-I5-03.
3. `select.py` and the acceptance commands read the list; `selection.yaml` holds no path rule (kept for the
   vocabulary of sets or removed; the report says which); the self-test table updated; `CATALOG.md` unchanged.
4. CI: a planning step from the list; images built, checks run and steps skipped by the planned elements;
   documentation-only still green with the D-064 line; pushes to `main` and `integration/**` still warm every
   image; the audit rule unchanged; no retry.
5. A table in the report of every entry of the list that the sources did not fix, with the decision and the reason.
6. Report: the scratch pull requests of AC-I5-12 with their run ids, closed without merging.

## Verification

- **V** `make lint-tools`, `make test-tools`, `make acceptance-selftest` exit 0; the selftest table of AC-I5-11
  passes; AC-I5-10 and NC-I5-03.
- **V** The scratch pull requests of AC-I5-12 and NC-I5-04 (the worker opens them, the verifier reads their CI
  logs and summaries; it does not open new ones unless one is missing).
- No acceptance set is run (D-083 item 6): the checks of the sets are not changed.
