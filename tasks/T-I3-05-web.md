# T-I3-05 web: H1, event types, source and replay state

Complexity: standard
Depends on: -
Can run in parallel with: T-I3-01 .. T-I3-04

## Goal

The page shows H1, draws all four event types, shows the data source and the
replay position and end, handles a rewound stream, and takes the instrument and
timing from runtime configuration.

## Allowed paths

`services/web/**`, the `web` entry of `deploy/compose.yaml`,
`deploy/.env.example` (its variables only).

## Contracts

`ws-protocol.md` ("Event types and market source state", rewind),
`gateway.openapi.yaml`, `market-source.schema.json`, `docs/design-i3.md`
("web"), selectors in `acceptance.md`.

## Deliverables

1. Runtime `config.json` written at container start; missing configuration is
   reported on the page; no `EURUSD` constant left.
2. `H1` in the switcher, in the remembered timeframe and in the subscriptions.
3. `MarkerLayout` by event type with unit tests (shape, side, colour, unknown
   type, several events on one candle, all four timeframes); tooltip text.
4. `SourceState` domain class, polling every 10 s and with each full load;
   `source-label`, `replay-cursor`, `replay-finished`; freshness rule with the
   floor and the finished state.
5. Rewind detection and automatic full load.
6. Selectors of `acceptance.md`; component tests with stubs.

## Verification

- `make test` and `make lint` exit 0.
- Component tests cover every row of the drawing table and the rewind and
  finished states.
- Container memory after 5 minutes of use is below 48 MiB.
