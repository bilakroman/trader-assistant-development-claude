# web

TypeScript, React, Vite; nginx at runtime (`docs/design.md`). One page with a candlestick chart
(TradingView Lightweight Charts), live candles and markers for `MARKER` strategy events.

## Layers

- `src/domain/`: `Candle`, `StrategyEvent`, `CandleSeries`, `EventLog` (merge rules: higher `sequence`
  wins, events deduplicated by `event_id`), `MarketSnapshot` (what the chart shows). No imports from
  outside the directory. Prices stay decimal strings; they become numbers only in
  `ui/chart/LightweightChartAdapter`.
- `src/api/`: `RestClient`, `WebSocketClient`, `MarketFeed` (loading order of `contracts/ws-protocol.md`:
  subscribe, buffer, load REST history after both `subscribed`, draw it, apply the buffer, then live).
  Browser access sits behind the ports `Fetcher` and `SocketFactory`.
- `src/ui/`: React components and hooks; the chart sits behind the `ChartAdapter` port.

## Page contract (`docs/acceptance.md`)

`data-testid`: `chart` (`data-candle-count`, `data-last-open-time`, `data-last-close`,
`data-marker-count`), `marker-times` (hidden, comma-separated `event_time` list), `synthetic-label`,
`connection-status` (`connected` / `disconnected`). The page talks only to its own origin (`/api/`,
`/ws`). No reconnection in iteration 1.

## Runtime

`Dockerfile`: Vite build, then `nginxinc/nginx-unprivileged` (uid 101, port 8080). `nginx.conf`
serves the static files and proxies `/api/` and `/ws` to `gateway:8080` (resolved per request, so nginx
starts before the gateway exists), adds the security headers and logs JSON lines to stdout.
`/health/live` and `/health/ready` are answered by nginx itself.

## Toolchain (`make lint-web`, `make test-web`)

- `dev/Dockerfile`: toolchain image, locked dependencies in `/node_modules`.
- `dev/lint.sh`: `tsc --noEmit`, ESLint (typescript-eslint strict), Prettier.
- `dev/test.sh`: Vitest. Unit tests in `test/unit/`, component test in `test/component/`. Message shapes
  are validated against the authoritative schemas mounted at `/contracts/schemas`.
- `test/mock-gateway/server.mjs`: mock gateway (fixture history on `/api/v1/candles`, fixture frames on
  `/ws`) for manual and container checks: `node test/mock-gateway/server.mjs`.
