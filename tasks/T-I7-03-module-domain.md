# T-I7-03 The market structure module: domain and synthetic sets

Complexity: hard (the domain), standard (the sets)
Depends on: T-I7-00

## Goal

The pure domain of the module (`market-structure.md`, MS-1 .. MS-28, MS-38 .. MS-42) inside `strategy-execution`,
checked on synthetic sets whose expected markups the owner approved.

## Requirements

`market-structure.md` (all `MS-n` except those of the run in the service: MS-29 .. MS-37 belong to T-I7-04);
the synthetic sets 1-6 and 10 of `test-context.md` (requirements to the sets in `design.md` are taken from it):

- the move of price is plausible: high and low cover open and close; a candle opens at the close of the previous
  one, except an intended gap;
- a candle comes as cumulative versions: high only rises, low only falls, open does not change;
- each set names its reversal threshold, proportionate to its candles (MS-20, MS-21); the value 50 of the original
  scheme belongs to that scheme only;
- each set checks the rule it names, and the version of a candle on which the rule fires is visible;
- the expected markup: fixed levels, erasings with their kind, changes of liquidity, the trend and its breaks with
  the timeframe, the pairs and whether each is closed; a schematic chart and a table;
- **the owner approves the expected markup before the code is checked on the set**.

## Constraints that matter

- The prototype is not a reference: the expected markup is derived from the rules, never from the prototype's
  output (`market-structure.md`, introduction).
- The sets and their expected markups are written by an agent that does not write the module.
- Pure domain: no I/O, no clock, no randomness.

## Results

The domain code with its unit tests; the data files of sets 1-6 and 10 with their expected markups; the owner's
approval of each markup recorded in the plan.

## Verification

`make lint-strategy-execution`, `make test-strategy-execution`, `make boundaries-strategy-execution`; AC-I7-05,
AC-I7-06, NC-I7-02.
