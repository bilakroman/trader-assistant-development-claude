# T-I2-08 web: login, timeframes, run control, reconnection

Complexity: standard
Depends on: T-I2-01
Can run in parallel with: T-I2-02 .. T-I2-07

## Goal

The web application of `docs/design.md`: login screen, timeframe switcher, run
panel with start and stop, markers of the active run only, automatic
reconnection, data-unavailable state.

## Allowed paths

`services/web/**`, the `web` entry of `deploy/compose.yaml`.

## Contracts

`openapi/gateway.openapi.yaml`, `ws-message.schema.json`, `ws-protocol.md`
(all of it), `run.schema.json`. Selectors in `docs/acceptance.md`.

## Deliverables

1. Domain classes `RunState`, `ConnectionState`; `CandleSeries` and
   `EventLog` with reset; unit tests for: merge by `state_version`, which
   markers are drawn (latest run, kept after stop, replaced when a new run
   starts), placement on every run/chart timeframe pair of
   `ws-protocol.md`, several markers on one candle all drawn and distinct,
   reconciliation after reconnect without duplicates, backoff sequence with
   jitter bounds.
2. API clients for session, runs and events (paging until
   `next_after_sequence` is null); WebSocket client with reconnection and
   close-code handling.
3. UI: login, logout, switcher, run panel, three-state connection indicator,
   data-unavailable banner, every selector of `docs/acceptance.md`.
4. Interface additions of `docs/design.md` (D-048): independent section
   states with retry, data freshness indicator, remembered timeframe, local
   time zone with its name shown. Unit tests for the freshness rule and the
   timeframe memory with an unreadable stored value; a component test with
   three events in one M15 candle showing three separate markers.
5. Component tests against a mocked gateway that follows the contracts.

## Verification

- `make test` and `make lint` exit 0; the image builds; CSP still passes in
  the browser (no console CSP errors).
- Against a running stack with T-I2-07 merged, or a contract-bound stub
  gateway: log in, switch timeframes, start and stop a run, reload, restart
  the gateway - the page behaves as in `docs/acceptance.md` AC-I2-03 .. 08, 10.
