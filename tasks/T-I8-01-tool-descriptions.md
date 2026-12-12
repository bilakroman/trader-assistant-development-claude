# T-I8-01 Tool descriptions and the common list (TD-18)

Complexity: standard (not above Sonnet, D-096)
Depends on: T-I8-00

## Goal
Every agent can tell from one list when to use a tool, how, and what it gets back.

## Requirements
`design-i8.md`, "Tool descriptions".

## Constraints that matter
The behaviour of the tools does not change; a mismatch of behaviour and description is a finding, not a silent fix.

## Results
The descriptions, the common list.

## Verification
AC-I8-02, AC-I8-03; `make lint-tools`, `make test-tools` if code of `tools` changed.
