# T-I8-05 market-data: the integration test and the request log (TD-12, TD-15)

Complexity: standard
Depends on: T-I8-00; runs of stacks after T-I8-02

## Goal
The integration test passes; REST requests are logged.

## Requirements
`design-i8.md`, "market-data".

## Constraints that matter
The test is not weakened.

## Verification
AC-I8-10, AC-I8-12; `make lint-market-data`, `make test-market-data`, `make boundaries-market-data`;
`make acceptance-dev SERVICE=market-data` when finished.
