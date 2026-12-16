# T-I9-02 The waiting tools (TD-22, TD-23)

Complexity: standard
Depends on: T-I9-00

## Goal
`wait-sweep` reports only real leftovers; one tool waits for CI.

## Requirements
`design-i9.md`, "Waiting tools".

## Constraints that matter
The other waits of `wait-for` behave as before. The documents that name `ci-wait` change with it, in the same task;
`AGENTS.md` comes with this package and is not edited.

## Results
The changed tool, `ci-wait` removed, the descriptions and rules.

## Verification
AC-I9-03, AC-I9-04, AC-I9-05; `make lint-tools`, `make test-tools`.
