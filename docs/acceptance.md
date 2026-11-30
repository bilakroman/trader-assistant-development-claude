# Acceptance, iteration 2

Goes to `/docs/acceptance.md` of the development repository, replacing the
iteration 1 version. Protected.

Iteration 2 is accepted when every check below passes on the target laptop
(2-3 CPU cores, about 4 GiB available to containers) and the owner confirms
AC-I2-18. Checks are implemented in task T-I2-10 under `/tests/acceptance`,
next to the iteration 1 checks, and are protected from then on.

## Test tooling

As in iteration 1 (Playwright in a container on the compose network, a test
client validating every payload against `/contracts/schemas`, timings derived
from `T` = `GENERATOR_CANDLE_INTERVAL_MS`, polling with timeouts instead of
fixed sleeps), plus:

- The suite creates its own throwaway account with `make set-password` input
  fed from the test harness, and its own secrets in a temporary directory; it
  never reads or prints the owner's secrets.
- `SESSION_IDLE_TIMEOUT_SECONDS` is lowered to 60 for AC-I2-04 only.
- RabbitMQ messages are observed through a test-only queue bound to the
  exchanges with a test account, created and removed by the suite.
- Stack operations (stop, start, restart of containers) are performed on the
  host by the runner script; assertions run in the container without the
  Docker socket, as in iteration 1.
- `make lint` is not part of the run.

## Stable selectors

Iteration 1 selectors keep their meaning (`chart` with its data attributes,
`marker-times`, `synthetic-label`, `connection-status`). `connection-status`
now has the texts `connected`, `reconnecting`, `disconnected`. New:

| `data-testid` | Element |
| --- | --- |
| `login-form`, `login-username`, `login-password`, `login-submit`, `login-error` | Login screen |
| `logout` | Logout button |
| `timeframe-M1`, `timeframe-M5`, `timeframe-M15` | Timeframe switcher; the active one has `aria-pressed="true"` |
| `chart` | Also exposes `data-timeframe` |
| `marker-candle-times` | Hidden element: for each drawn marker, in the order of `marker-times`, the `open_time` of the chart candle it is drawn on, comma-separated |
| `marker-labels` | Hidden element: the labels of drawn markers in the order of `marker-times`, comma-separated |
| `run-state` | Text: `none`, `starting`, `running`, `stopping`, `stopped`, `failed`; attribute `data-run-id` when a run is shown, `data-reason` when a reason is known |
| `run-start`, `run-stop` | Buttons; `disabled` when not allowed |
| `data-unavailable` | Visible only in the data-unavailable state |
| `section-status-chart`, `section-status-run`, `section-status-markers` | Hidden elements with text `loading`, `ok` or `error` for each screen section |
| `data-freshness` | Text `fresh` or `delayed`; attribute `data-age-seconds` |
| `time-zone` | The displayed time zone name exactly as the browser reports it, e.g. `Europe/Kyiv` or its alias `Europe/Kiev` (decision D-052) |

## Checks

| ID | Check | Pass condition |
| --- | --- | --- |
| AC-I2-01 | `make clean && make secrets && make up` (account set) | Exit 0 within 300 s; all 16 long-running containers healthy; `kafka-init` and `rabbitmq-init` exited 0; start timestamps follow the start order of `design.md` |
| AC-I2-02 | Without a session: open the page; call every `/api` path of `gateway.openapi.yaml` except login and logout; open `/ws` | Only `login-form` is shown; every call answers 401 `UNAUTHORIZED` problem+json; the WebSocket upgrade is answered 401 |
| AC-I2-03 | Log in with the test account; then with a wrong password | Correct: within 10 s `chart` has `data-timeframe` `M1`, `data-candle-count` >= 300, `synthetic-label` visible, `connection-status` `connected`; the cookie is `HttpOnly` and `SameSite=Strict`. Wrong: `login-error` visible, no cookie set, a `login_failed` audit line in Loki |
| AC-I2-04 | With idle timeout 60 s: (a) keep the page open without any action for 150 s; (b) close the page, wait 70 s, open it again; (c) log in and press `logout` | (a) the page stays on the chart, REST still answers 200; (b) the page shows `login-form`, REST with the old cookie answers 401, a `session_expired` audit line is present; (c) the page returns to `login-form`, REST answers 401, the WebSocket was closed with 4401, a `logout` audit line is present |
| AC-I2-05 | Switch to M5, then M15, then M1; watch each for 4 x T (M1) or one full M5 interval | Each shows >= 300 candles; for 3 closed M5 and 3 closed M15 candles, OHLC equal the aggregation of their M1 candles from REST; on M5 the last candle updates while M1 candles close |
| AC-I2-06 | With the chart on M1 press `run-start`; observe 6 M5 candles; then `POST /api/v1/runs` again | The run's `timeframe` is `M5` (D-047); `run-state` goes `starting` -> `running` within 10 s; events of the run have `sequence` 1, 2, ... without gaps, `details.timeframe` `M5`, `event_time` = `open_time` of every fifth closed M5 candle since the run started; `marker-times` lists the same times; `run-start` is disabled; the second request answers 409 `CONFLICT` |
| AC-I2-07 | Press `run-stop`; wait 6 x T; start again | `run-state` `stopping` -> `stopped` within 10 s; no event of the old run is published after `stopped`; `marker-times` still equals the stopped run's stored events; the new run has a different `run_id`, its first event has `sequence` 1, and once it is `starting` `marker-times` holds only its own events |
| AC-I2-08 | With an active run that has >= 2 markers, reload the page; stop the run; reload again | After the first reload `marker-times` equals the run's stored events (no duplicates) and a new marker appears within the run's next five candles; after stopping and reloading `marker-times` equals the stopped run's stored events |
| AC-I2-09 | With an active run, `make down && make up` | The first 300 M1 candles from REST are identical before and after; the newest candle after the restart is later than before it; the former run is `stopped` with reason `executor_restarted` or `shutdown`; `run-state` shows it and `marker-times` equals its stored events; the number of the run's events in `strategy-outcomes` equals the number seen on `strategy.events.v1` before the restart |
| AC-I2-10 | With an active run: restart `gateway`; separately, force a buffer overflow (`WS_OUT_BUFFER=5` in a test stack) | `connection-status` shows `reconnecting`, then `connected` without a page reload; afterwards candles of the chart equal REST for the visible range (identity and latest `sequence`), and `marker-times` equals the run's stored events, without duplicates |
| AC-I2-11 | Stop `market-data` for 4 x T, then start it | `data-unavailable` appears within 4 x T after a failing request and disappears within 20 s after `market-data` is healthy again; the page is not reloaded |
| AC-I2-12 | Grafana and Loki | `127.0.0.1:3000` without login redirects to the login page; with the admin password the provisioned dashboard exists; Prometheus reports `up == 1` for every scrape target; after the suite itself loads the page, starts a run, waits for its first event and stops it (decision D-050 of the documentation repository), Loki has log lines of every application container within the last 5 minutes; a correlation id taken from a REST response finds lines of `gateway` and of the service it called |
| AC-I2-13 | Validate everything observed in AC-I2-02..11, including RabbitMQ messages from the test queue | Every Kafka and RabbitMQ message, WebSocket frame and REST response validates against its schema; `contracts/validate.py` exits 0 and all iteration 1 examples still pass |
| AC-I2-14 | Inspect the running stack and the repository | Only the ports of the containers table in `design.md` are published (web 8080, grafana 3000, alloy 12201/udp, and the administrator ports 15672, 9090, 5432, 6379, 9094), all on `127.0.0.1`; every main process runs with a non-zero UID; a secret scan of the working tree and the full git history finds nothing; no container mounts the Docker socket; with each service's credentials: `market-data` cannot connect to the `strategy_outcomes` database, `strategy-outcomes` cannot produce to `market.candles.v1`, `strategy-execution` cannot read `strategy-management.status`; `make audit` exits 0 |
| AC-I2-15 | `make measure` after 10 minutes with an active run | Every container has the limits of `design.md`; none exceeds its memory limit; the table is saved to `reports/i2-resources.md` |
| AC-I2-16 | `make lint` (run separately, stack stopped) | Exit 0, including the boundary check for all six services |
| AC-I2-17 | Iteration 1 checks AC-I1-02, AC-I1-03, AC-I1-06, AC-I1-07 and AC-I1-11 | Pass after the harness logs in; no assertion of these checks is changed. AC-I1-04 and AC-I1-05 are superseded by AC-I2-06 and AC-I2-08: the strategy now runs on M5 (D-047) and the latest run's markers are restored after a reload (D-044) |
| AC-I2-20 | Markers across timeframes (D-046, D-047): with a run that has >= 2 markers, switch the chart M5 -> M15 -> M1 -> M5, recording the requests | On every timeframe `marker-times` equals the run's events; `marker-candle-times` is, per marker, the `open_time` of the chart candle containing its `event_time` (on M5 equal to `event_time`, on M1 equal to `event_time`, on M15 `event_time` rounded down to 15 minutes); each switch issues one `GET /api/v1/candles` and no `GET /api/v1/runs/{run_id}/events`; a marker published during the switches appears. Several markers on one candle: the strategy of iteration 2 never puts two on one M15 candle, so this is covered by the web component tests of T-I2-08 (3 events in one candle -> 3 separate markers with different labels) |
| AC-I2-21 | Interface additions (D-048): (a) stop `strategy-outcomes` while a run is active, reload; (b) pause candle publication (stop `market-data`) while the WebSocket stays open; (c) switch to M15, reload; (d) open the page with browser time zone `Europe/Kyiv` | (a) candles move, `run-start`/`run-stop` work, `section-status-markers` is `error` while `section-status-chart` and `section-status-run` are `ok`; after `strategy-outcomes` returns the markers appear without a reload. (b) `connection-status` stays `connected` and `data-freshness` becomes `delayed` within 4 x the update interval, then `fresh` after restart. (c) the chart opens on M15. (d) `time-zone` shows the name the browser reports for `Europe/Kyiv` (`Europe/Kyiv` or its IANA alias `Europe/Kiev`, D-052). The axis labels are drawn on a canvas and are checked manually in AC-I2-18 (D-051) |
| AC-I2-19 | Administrator access: for every endpoint of `design.md`, "Administrator access to infrastructure", including Kafka UI after `make admin-tools-up` | With `admin` and the password from its file: the web interface opens or the client connects and can list databases, keys, queues or topics. Without a password or with a wrong one: refused. No application service account can log in to the RabbitMQ management interface. `make admin-info` output contains no password |
| AC-I2-18 | Owner logs in at `http://127.0.0.1:8080`, switches timeframes, starts and stops the strategy, opens Grafana and the administrator interfaces; checks that the chart's time axis labels show candle times in the local time zone (D-051) | Owner confirms the behaviour. Manual |

## Negative checks

| ID | Check | Pass condition |
| --- | --- | --- |
| NC-I2-01 | `GET /api/v1/candles?instrument=GBPUSD&timeframe=M1` with a session | 404 `NOT_FOUND` |
| NC-I2-02 | `POST /api/v1/runs` without `instrument`; with an extra field `timeframe`; with `instrument` `GBPUSD` | 400 `VALIDATION_FAILED`; 400 `VALIDATION_FAILED`; 404 `NOT_FOUND` |
| NC-I2-03 | `POST /api/v1/runs/{random uuid}/stop` | 404 `NOT_FOUND` |
| NC-I2-04 | Kill the run process inside `strategy-execution` | The run becomes `failed` with reason `process_exited` within 10 s; the UI shows it and keeps its markers; `strategy-execution` stays healthy; a new start works |
| NC-I2-05 | Stop `strategy-outcomes-worker` during an active run for 10 x T, then start it | Live markers keep appearing meanwhile; after the restart every event of the run is stored exactly once (count and sequences 1..n) |
| NC-I2-06 | Publish a malformed message to `strategy-execution.commands` | It lands in `run.dead-letter`; `strategy-execution` logs it and processes the next valid command |
| NC-I2-07 | Stop `rabbitmq` right after pressing `run-start`, start it again after 5 s | If the broker is reachable again at least 10 s before the 60 s start timeout (at most 50 s after `run-start`), the run reaches `running`. If it returns later, the run reaches `running`, or `failed` with `start_timeout` not earlier than 60 s after `run-start`. The run never stays `starting`. The 10 s margin covers the reconnection of `strategy-management` and `strategy-execution` (owner decision D-077) |
| NC-I2-08 | Send an invalid frame to `/ws` | `error` frame; the connection stays open |

## Iteration report

After the checks, the lead agent writes `reports/i2-summary.md`: the result of
each check, the measured resources compared with iteration 1, all
substitutions and deviations collected from task reports, open change
requests, known limitations, and the lead's view on what the MVP package must
change.
