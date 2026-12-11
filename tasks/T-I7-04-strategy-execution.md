# T-I7-04 strategy-execution: interface, warm-up, the run of the module

Complexity: hard
Depends on: T-I7-00; part (b) needs T-I7-03 (the domain)

## Goal

`strategy-execution` runs the strategy `market-structure` on candle versions with its warm-up, synchronization,
recovery and late versions, and emits its events by the contracts 1.4.0; the demo strategies behave as before.

## Requirements

`design.md`, "strategy-execution", items 1-7; `market-structure.md`, MS-4, MS-6, MS-22, MS-24 .. MS-26,
MS-29 .. MS-40; `contracts/streams.md`, `strategy.events.v1` rules 5 and 6; the sets 7-9 of `test-context.md`
(same requirements to the sets as in T-I7-03; the owner approves their expected results before the code is checked
on them).

## Constraints that matter

- The limits of the container do not change (384 MiB, 1.0 CPU); if the module does not fit, a change request with
  the measured memory.
- The five demo strategies produce the same events as before.
- No change of `strategy-management` code; the strategy is selected by configuration.
- The sets 7-9 and the acceptance checks are written by an agent that did not write (b).

## Results

The interface, the warm-up, the run of the module, the strategy `market-structure` in the catalogue; the sets 7-9;
the description for agents of how to run the strategy in the dev stack (variables, replay mode).

## Verification

`make lint-strategy-execution`, `make test-strategy-execution`, `make boundaries-strategy-execution`; AC-I7-07 ..
AC-I7-11, NC-I7-03, NC-I7-05; `make acceptance-dev SERVICE=strategy-execution` when the work is finished.
