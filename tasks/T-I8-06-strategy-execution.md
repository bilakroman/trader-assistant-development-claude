# T-I8-06 strategy-execution: counters and marker fields (TD-17, TD-13)

Complexity: standard
Depends on: T-I8-00

## Goal
Late, missed and recovered versions are counted; an event can carry the marker fields.

## Requirements
`design-i8.md`, "strategy-execution"; `contracts/streams.md`, `strategy.events.v1` rule 7.

## Constraints that matter
No strategy changes its events.

## Verification
AC-I8-13, AC-I8-14; `make lint-strategy-execution`, `make test-strategy-execution`,
`make boundaries-strategy-execution`; `make acceptance-dev SERVICE=strategy-execution` when finished.
