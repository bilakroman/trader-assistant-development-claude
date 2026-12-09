# T-I7-02 TD-10 and TD-11: the start line of market-data, the split of the test of AC-I3-02

Complexity: standard (two small parts)
Depends on: T-I7-00

## Goal

`market-data` writes `service started` to its log (TD-10); the behaviour of the import is checked in the dev
acceptance of `market-data` (TD-11).

## Requirements

`design.md`, "TD-10" and "TD-11"; `acceptance.md`, "AC-I3-02, new wording".

## Constraints that matter

- Only the start line changes in the log of `market-data`; the other services do not change (owner, 2026-12-09:
  the line is not mandatory for the services).
- The split of the test does not change what is checked.
- The test is changed by an agent that did not write the change of `market-data` (D-053 item 5).

## Results

The fix in `market-data`; the two tests with their kinds; the row of AC-I3-02 in `CATALOG.md` and in
`/docs/acceptance-i3.md` with the new wording.

## Verification

`make lint-market-data`, `make test-market-data`, `make boundaries-market-data`; AC-I7-01, AC-I7-02;
`make acceptance-dev SERVICE=market-data` when the work on the service is finished.
