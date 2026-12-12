# T-I8-07 web: marker presentation and its acceptance (TD-13, CR-T-I7-06-2)

Complexity: hard
Depends on: T-I8-00 (contracts 1.5.0)

## Goal
Markers are drawn, grouped and updated by contract set 1.5.0; the acceptance set of `web` passes.

## Requirements
`contracts/ws-protocol.md`, "Which markers are drawn", "Marker actions", "Marker presentation"; `design-i8.md`,
"web".

## Constraints that matter
The same events give the same picture live and after a reload. The acceptance checks and stubs are changed by an
agent that did not write the code; no check is weakened beyond the new rules.

## Verification
AC-I8-15 .. AC-I8-19, NC-I8-04; `make lint-web`, `make test-web`, `make boundaries-web`; `make
acceptance-dev SERVICE=web` and `SERVICE=gateway`.
