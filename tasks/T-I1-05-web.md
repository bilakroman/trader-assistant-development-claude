# T-I1-05 web application

Complexity: standard
Depends on: T-I1-01
Can run in parallel with: T-I1-02, T-I1-03, T-I1-04

## Goal

The `web` application of `docs/design.md`: chart with live candles and markers,
served by nginx that also proxies `/api/` and `/ws` to the gateway.

## Allowed paths

`services/web/**`, the `web` entry of `deploy/compose.yaml`.

## Contracts

`contracts/openapi/gateway.openapi.yaml`, `contracts/schemas/ws-message.schema.json`,
`contracts/ws-protocol.md` (loading order and merge rules).

## Deliverables

1. `domain/`: candle and event model classes; the merge rules as methods of
   `CandleSeries` and `EventLog`, with unit tests: higher `sequence` wins, equal or lower ignored, events
   deduplicated by `event_id`, buffered messages applied after REST history in
   the right order, decimal strings converted to numbers only at the chart edge.
2. `api/`: REST client and WebSocket client implementing the loading order.
3. `ui/`: one page with the chart, the synthetic data label, the connection
   indicator, markers for `MARKER` events. All `data-testid` attributes and
   `data-*` values of `docs/acceptance.md` are present and kept in sync with
   what is rendered.
4. nginx configuration: static files, `/api/` and `/ws` proxied to
   `gateway:8080` with WebSocket upgrade headers, security headers
   (`X-Content-Type-Options`, `X-Frame-Options`, a restrictive
   `Content-Security-Policy`), non-root nginx.
5. Dockerfile: build stage with Node, runtime stage with pinned nginx.
6. Tests: unit tests of `domain/` and `api/` with a mocked WebSocket and REST;
   a component test rendering the page against a **mock gateway** that serves
   fixture history and pushes fixture frames.

## Verification

- `make test` and `make lint` exit 0.
- The built container serves the page on `127.0.0.1:8080` and returns the
  security headers.
- With the mock gateway the page shows the fixture candles and one marker.
