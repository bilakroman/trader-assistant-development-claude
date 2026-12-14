# T-I9-03 market-data: replay pause and Go version (BL-8, TD-20)

Complexity: hard
Depends on: T-I9-00

## Goal
The replay can be paused and resumed; the service is built with go1.26.12.

## Requirements
`design-i9.md`, "Replay pause" item 1, "Go version"; `contracts/streams.md`, candles rule 10;
`contracts/openapi/market-data.openapi.yaml`.

## Constraints that matter
Nothing is published after the answer to a pause; no candle skipped, repeated or sent in a burst. The pause is not
stored.

## Verification
AC-I9-06 .. AC-I9-09, AC-I9-16, NC-I9-01; `make lint-market-data`, `make test-market-data`,
`make boundaries-market-data`, `make integration-market-data`; `make acceptance-dev SERVICE=market-data` when
finished.
