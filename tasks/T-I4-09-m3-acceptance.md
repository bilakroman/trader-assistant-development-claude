# T-I4-09 Acceptance checks of M3

Complexity: standard
Depends on: T-I4-05
Can run in parallel with: T-I4-06, T-I4-07, T-I4-08

## Goal

The M3 checks of `acceptance-i4.md` in their sets, written from the
documentation, not from the services' code. Given to an agent that did not
write the services.

## Allowed paths

`tests/acceptance/**`, `tests/fixtures/**` (only additions needed for M3).

## Contracts

All of `/contracts`; `docs/acceptance-i4.md` (AC-I4-08 .. 14, NC-I4-01, 02).

## Deliverables

1. `M3` in the oracle, with a self-check against hand-computed candles of the
   fixture (gaps included).
2. AC-I4-08, 09 and NC-I4-01, 02 (`market-data` set); AC-I4-10 (`gateway`);
   AC-I4-11 (strategy sets); AC-I4-12 (`web`); AC-I4-13 (`system`); AC-I4-14
   (every set); stubs serving M3 where a set needs them.
3. `CATALOG.md` updated with the new ids.

## Verification

- `make acceptance-selftest` exits 0.
- Every new check fails against the services of `integration/i4` before
  T-I4-06 .. 08 are merged (it tests something new) and passes after them; the
  lead runs the second part at integration.
