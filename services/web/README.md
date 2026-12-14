# web

TypeScript, React, Vite; nginx at runtime (`docs/design.md`). Login screen, then one page with a candlestick chart
(TradingView Lightweight Charts), timeframe switcher (M1, M3, M5, M15, H1), run panel (Start, Stop), live candles
and the markers of the latest run (`docs/design.md`, `contracts/ws-protocol.md`).

## Layers

- `src/domain/`: no imports from outside the directory. `Candle`, `CandleSeries` (reset), `StrategyEvent`,
  `EventLog` (dedupe by `event_id`, reset), `RunState` (merge by `state_version`), `RunTracker` (latest run),
  `Timeframe`, `ConnectionState` (connected, reconnecting, disconnected), `ReconnectBackoff` (1, 2, 4 ... 15 s,
  up to 20 % jitter, never above 15 s), `DataFreshness` (injected clock, floor, pause and end of replay), `SourceState` (answer of `GET /api/v1/source`),
  `RuntimeConfig`, `MarkerAppearance` and `MarkerLayout` (placement on the candle containing `event_time`;
  side, shape and colour by event type; tooltip text), `ChartState` (the page's data and the rules that combine it), `PageView`.
  Prices stay decimal strings; they become numbers only in `ui/chart/LightweightChartAdapter`.
- `src/api/`: `GatewayHttp` with `SessionClient`, `CandlesClient`, `RunsClient`, `EventsClient` (paging),
  `WebSocketClient` (reconnection, close codes, 4401 ends the session), `MarketFeed` (page loading order, three
  independent sections chart/run/markers with their own retry), `RunControl`, `ReplayControl` (pause and resume), `TimeframeMemory`, `SourceClient` (read with every full load and every 10 s), `RuntimeConfigClient`
  (`/config.json`; rewind of the replay starts a full load). Browser access
  sits behind the ports `Fetcher`, `SocketFactory`, `Scheduler`, `KeyValueStore`.
- `src/ui/`: React components and hooks; the chart sits behind the `ChartAdapter` port.

## Page contract (`docs/acceptance.md`)

In replay mode the button `replay-pause` pauses or resumes the replay and `replay-paused` says that it is paused;
`replay-error` shows a refused or failed request (`contracts/ws-protocol.md`, "Replay pause").

All `data-testid` selectors of the iteration 2 acceptance document are implemented (login, timeframe, run,
markers, section status, freshness, time zone). The page talks only to its own origin (`/api/`, `/ws`).
The iteration 3 selectors `timeframe-H1`, `source-label`, `replay-cursor`, `replay-finished`, `marker-types` and
`marker-sides` are implemented too (`marker-tooltips` and, for contract set 1.5.0,
`marker-colours` are extra hidden elements; every list has one entry per drawn marker, a group being one).

## Runtime configuration

`docker-entrypoint.d/40-runtime-config.sh` writes `/tmp/config.json` at container start; nginx serves it as
`/config.json` and the page reads it before anything else (it draws nothing and says what is missing if the file
is absent or incomplete). Inputs: `CHART_INSTRUMENT`, and `UPDATE_INTERVAL_MS`, `FRESHNESS_FLOOR_MS`; when the
last two are not set they are derived from `MARKET_DATA_MODE`, `GENERATOR_CANDLE_INTERVAL_MS`,
`GENERATOR_UPDATES_PER_CANDLE` and `REPLAY_CANDLES_PER_SECOND` as in `docs/design-i3.md`.

## Runtime

`Dockerfile`: Vite build, then `nginxinc/nginx-unprivileged` (uid 101, port 8080). `nginx.conf`
serves the static files and proxies `/api/` and `/ws` to `gateway:8080` (resolved per request, so nginx
starts before the gateway exists), adds the security headers and logs JSON lines to stdout.
`/health/live` and `/health/ready` are answered by nginx itself.

## Toolchain (`make lint-web`, `make test-web`)

- `Dockerfile`, target `dev`: toolchain image, locked dependencies in `/node_modules`.
- `dev/lint.sh`: `tsc --noEmit`, ESLint (typescript-eslint strict), Prettier.
- `dev/test.sh`: Vitest. Unit tests in `test/unit/`, component test in `test/component/`. Message shapes
  are validated against the authoritative schemas mounted at `/contracts/schemas`.
- `test/support/MockGateway.ts`: in-memory gateway following `gateway.openapi.yaml`, validating its bodies
  against the schemas; `PageHarness` wires it to a fake socket for the feed and component tests.
- `test/mock-gateway/server.mjs`: stub gateway for manual and container checks (login `owner` with
  `MOCK_PASSWORD`, runs, events, `/ws`): `node test/mock-gateway/server.mjs`.
