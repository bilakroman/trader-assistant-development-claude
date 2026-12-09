# T-I7-05 gateway and web: all events, the timeframe label, marker actions

Complexity: standard
Depends on: T-I7-00 (contracts 1.4.0 only)

## Goal

The page gets all events of the run whatever their timeframe, shows the timeframe of each event, and applies the
marker actions (`contracts/ws-protocol.md`, 1.4.0).

## Requirements

`contracts/ws-protocol.md`: the table of channels, "Which markers are drawn", "Marker actions"; `design.md`,
"gateway and web".

## Constraints that matter

- A `MARKER` without an action is drawn as before; `BUY`, `SELL`, `MESSAGE` as before.
- The same events give the same picture live and after a reload (the order of `sequence`).
- (a) `gateway` and (b) `web` have independent write sets; the acceptance checks are written by an agent that did
  not write the code.

## Results

The matching in `gateway`; in `web` the marker actions, the timeframe label, the events of all timeframes.

## Verification

`make lint-gateway`, `make test-gateway`, `make boundaries-gateway`, the same for `web`; AC-I7-12, AC-I7-13,
NC-I7-01; `make acceptance-dev SERVICE=gateway` and `SERVICE=web` when the work on each is finished.
