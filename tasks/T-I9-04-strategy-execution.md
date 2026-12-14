# T-I9-04 strategy-execution: markers, lost events, pause (BL-7, TD-19, BL-8)

Complexity: standard
Depends on: T-I9-00

## Goal
The markers of `market-structure` look as the owner asked; no marker event is lost after a lost range; a pause of
the replay changes nothing in a run.

## Requirements
`design-i9.md`, "Markers of the module", "TD-19", "Replay pause" item 4; `market-structure.md`, MS-43 .. MS-47.

## Constraints that matter
The rules of the markup do not change. TD-19: the test first.

## Verification
AC-I9-10 .. AC-I9-12; `make lint-strategy-execution`, `make test-strategy-execution`,
`make boundaries-strategy-execution`; `make acceptance-dev SERVICE=strategy-execution` when finished.
