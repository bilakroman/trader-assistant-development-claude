# T-I9-05 gateway and web: the pause control and the checks of web (BL-8, TD-21)

Complexity: hard
Depends on: T-I9-00; accepted after T-I9-03

## Goal
The owner pauses and resumes the replay from the page; the two cases of TD-21 are checked.

## Requirements
`design-i9.md`, "Replay pause" items 2 and 3, "web checks"; `contracts/ws-protocol.md`, "Replay pause".

## Constraints that matter
The control does not depend on a run. The acceptance checks and stubs are changed by an agent that did not write
the code; no check is weakened.

## Verification
AC-I9-13 .. AC-I9-15, AC-I9-17, NC-I9-02, NC-I9-03; `make lint-<service>`, `make test-<service>`,
`make boundaries-<service>` and `make acceptance-dev SERVICE=<service>` of `gateway` and `web`.
