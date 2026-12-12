# T-I8-04 dev-up restarts a service of a running stack (TD-16)

Complexity: simple
Depends on: T-I8-02

## Goal
`make dev-up` restarts a service of a running dev stack.

## Requirements
`design-i8.md`, "TD-16".

## Constraints that matter
The registry of users and the refusals stay.

## Verification
AC-I8-09; `make lint-tools`, `make test-tools`.
