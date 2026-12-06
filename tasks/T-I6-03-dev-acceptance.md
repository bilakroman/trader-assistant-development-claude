# T-I6-03 TD-6 (b): the dev acceptance

Complexity: standard
Depends on: T-I6-01 accepted and merged; the dev run of one service (deliverable 4) needs T-I6-02 merged

## Goal

The acceptance of one service on dev: every check of the catalogue has a kind; the container rules of
`compose-check` run for one service; the user and secrets checks of AC-I2-14 run for each service; one command
runs the checks of a service that are not specific to prod, in a temporary project of its set that takes the permanent dev image of the service (T-I6-02) as its base. Source: TD-6 of `plan.md`, D-080
items 2 and 5.

## Requirements

`design.md`, "TD-6", items 9 to 13, with the facts of the code: the kinds `behaviour`, `prod`, `dev` in
`CATALOG.md` and the self-check; the mode of one service in `compose-check` and the removal of the check of the
sum of memory limits from the tool; the user and secrets checks per service; the dev run of one service.

## Constraints that matter

- The system set and `make acceptance-all` stay prod acceptance (D-080 item 3); the dev run of one service does
  not run other sets and does not wait for other services.
- The check of the sum of memory limits is removed from the tool, not made optional. The duty of D-083 item 7 (the
  agent who changes a limit checks the total and tells the owner) is not changed; the lead adds a note to the tool's
  `README`.
- A check is never weakened or deleted to make a kind fit; a check whose kind is unclear is marked with the safer
  kind and listed for the owner (item 9). The assertions of the checks in `sets/**` do not change; the new checks
  are added.
- The dev run uses the named blocks of T-I6-01 and the host load rule of D-082.
- Protected paths (`tests/acceptance/**`, `tools/compose-check`) are named by the lead in the brief.

## Deliverables

1. The kind marker of every test and the kind of every row (`behaviour`, `prod`, `dev`, `tool`, `manual`, `inactive`), the generated column, the self-check, and the count per kind.
2. `compose-check` of one service, the removal of the sum, the tests (including the mutated configuration).
3. The user and secrets checks in the common checks of the service sets.
4. The dev run of one service and its `README` (what it runs, what it skips and why).
5. Rows in `CATALOG.md` for AC-I6-12 .. 15 and NC-I6-04 .. 05.
6. Report: the real names, the list of rows marked `prod` and `dev` and of rows whose kind was not clear.

## Verification

- **V** `make lint-tools`, `make test-tools`, `make acceptance-selftest` and the style check of the acceptance code.
- **V** AC-I6-12 .. 15, NC-I6-04 .. 05 as written in `acceptance.md`; the one dev run of one service.
- No other acceptance set is run.
