# T-I5-02 TD-4: load collector and monitor

Complexity: standard
Depends on: T-I5-00

## Goal

The host load of the development machine is recorded without a model, and the lead gets one notice when the rule
of D-082 breaks. Source: TD-4 of `plan.md`, D-082, D-072 and D-074 (the model for the command).

## Allowed paths

`tools/load-monitor/**` (new: code, tests, `README.md`); `Makefile` (the new targets and `.PHONY` only);
`tools/README.md` (one line); `tools/dev/lint.sh` and `tools/dev/test.sh` (only to add `load-monitor` to the list; owner, CR-T-I5-00-1); `plans/<brief ids>.md`, `reports/T-I5-02.md`. Not allowed: `services/**`,
`deploy/**`, `tests/acceptance/**`, `.github/**`.

## Contracts

None. `docs/design-i5.md` ("TD-4"), the structure and exit-code style of `tools/usage-limit/` (read its
`README.md` and the wait command only).

## Deliverables

1. The collector, its start, stop and status targets, one instance, CSV columns and files as `design.md` says;
   standard library only; no host installation.
2. The monitor `make load-wait-critical` with its exit codes 0, 1, 3, 4, its thresholds as environment variables,
   its message with the agents' heaviest processes and containers (best effort, with the stated fallback).
3. The cleanup request of old files (never a deletion).
4. Unit tests with scaled durations; `tools/load-monitor/README.md`: commands, columns, codes, variables, how
   agents are told apart, the limits of that.
5. Report: the target names chosen, the default of `LOAD_MEM_FULL_PERCENT` and of `LOAD_MONITOR_DIR`, what the
   attribution of agents' load can and cannot tell on this machine.

## Verification

- **V** `make lint-tools` and `make test-tools` exit 0 (the new tests are counted in the summary line).
- **V** AC-I5-06 .. AC-I5-09 and NC-I5-02 as written in `acceptance.md`.
- No acceptance set is run (D-083 item 6). The collector writes only to `LOAD_MONITOR_DIR`; the test run points it
  to a temporary directory and removes it.
