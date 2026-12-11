# T-I7-01 Tools: the registry of the dev stack, the default tag of the collector

Complexity: standard
Depends on: T-I7-00

## Goal

Several agents of this iteration use the dev stack at once (`market-data`, `strategy-execution`, `gateway`, `web`):
the dev stack knows who uses which service (D-092 item 4). The collector's default tag names no iteration (D-092
item 2).

## Requirements

`design.md`, "Tools", items 1 and 2.

## Constraints that matter

- The registry is outside git; it never changes a container of another agent.
- The existing files of `deploy/` do not change.
- (a) is merged into `integration/i7` before two agents use the dev stack at once (`design.md`, constraint 2).

## Results

The registry in the dev stack commands with its description for agents; the collector's default tag and README.

## Verification

AC-I7-03, AC-I7-04, NC-I7-04; `make lint-tools`, `make test-tools`.
