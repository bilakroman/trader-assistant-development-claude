# Acceptance, iteration 1

Goes to `/docs/acceptance.md` of the development repository. Protected.

Iteration 1 is accepted when every check below passes on the target laptop
(2 CPU cores, about 4 GiB available to containers) and the owner confirms
AC-I1-12. Checks are implemented once, in task T-I1-07, under
`/tests/acceptance`, and are protected from then on.

## Test tooling

- Browser checks: Playwright, headless Chromium, run in a container on the
  compose network against `http://web:8080`.
- Stream and API checks: a test client that consumes Kafka topics, calls REST
  and opens WebSocket connections, validating every payload against
  `/contracts/schemas`.
- All timing expectations are derived from `GENERATOR_CANDLE_INTERVAL_MS`
  (`T` below, default 2000 ms). Tests use polling with timeouts, never fixed
  sleeps as assertions.

## Stable selectors

| `data-testid` | Element |
| --- | --- |
| `chart` | Chart container; exposes `data-candle-count`, `data-last-open-time`, `data-last-close`, `data-marker-count` attributes kept in sync with the rendered series |
| `marker-times` | Hidden element whose text is the comma-separated `event_time` list of drawn markers, ascending |
| `synthetic-label` | "Synthetic data" label |
| `connection-status` | Text `connected` or `disconnected` |

## Checks

| ID | Check | Pass condition |
| --- | --- | --- |
| AC-I1-01 | `make up` from a clean state | Exit code 0 within 180 s; `kafka`, `market-data`, `strategy-execution`, `gateway`, `web` are healthy; `kafka-init` exited 0. Start timestamps show each container started after its dependency became healthy |
| AC-I1-02 | Open the page | Within 10 s `chart` has `data-candle-count` >= 300; `synthetic-label` is visible; `connection-status` is `connected` |
| AC-I1-03 | Watch the page for 6 x T | `data-last-close` changes at least twice while `data-last-open-time` is unchanged; `data-candle-count` grows by at least 4; the page is not reloaded |
| AC-I1-04 | Consume `strategy.events.v1` and `market.candles.v1` for 22 x T | Events of one `run_id` have `sequence` 1, 2, 3, 4 without gaps; consecutive `event_time` values are exactly 5 minutes apart; every `event_time` equals the `open_time` of a closed candle; no two events share `event_id`; `marker-times` on a page opened before the first event lists the same times |
| AC-I1-05 | Reload the page after at least 2 markers were drawn | After reload `data-candle-count` >= 300; `data-marker-count` is 0; within 6 x T it becomes 1 |
| AC-I1-06 | `make down && make up` with the same seed; request the first 300 candles before and after | The two responses are identical for `open_time`, `open`, `high`, `low`, `close` of every candle |
| AC-I1-07 | Validate everything observed in AC-I1-02..06 | Every Kafka message, WebSocket frame and REST response validates against its schema; `contracts/validate.py` exits 0 |
| AC-I1-08 | Inspect the running stack and the repository | Only `web` publishes a port and it is bound to `127.0.0.1`; every container's main process runs with a non-zero UID; a secret scan of the repository finds nothing; no container mounts the Docker socket |
| AC-I1-09 | `make measure` after 5 minutes of running | Every container has memory and CPU limits equal to `design.md`; no container exceeds its memory limit; the table is saved to `reports/i1-resources.md` |
| AC-I1-10 | `make lint` | Exit code 0, including `tools/check-boundaries` |
| AC-I1-11 | Restart with `GENERATOR_CANDLE_INTERVAL_MS=1000`, `GENERATOR_SEED=7`, `GENERATOR_HISTORY_CANDLES=100` | Candle pace doubles; history differs from seed 42; the page shows at least 100 candles. No code change |
| AC-I1-12 | Owner opens `http://127.0.0.1:8080` | Owner confirms the behaviour. Manual |

## Negative checks

| ID | Check | Pass condition |
| --- | --- | --- |
| NC-I1-01 | `GET /api/v1/candles` without `instrument` | 400, `application/problem+json`, `code` = `VALIDATION_FAILED` |
| NC-I1-02 | Stop `market-data`, then `GET /api/v1/candles` through the gateway | 502, `code` = `UPSTREAM_UNAVAILABLE`, `retryable` = true; gateway stays alive |
| NC-I1-03 | Publish a malformed message to `market.candles.v1` | `strategy-execution` and `gateway` log an error with topic and offset, skip it and keep processing; the next valid candle is delivered |
| NC-I1-04 | Send an invalid frame to `/ws` | Server answers with a frame of type `error`; the connection stays open |
| NC-I1-05 | Kill the strategy run process inside `strategy-execution` | Container reports not-ready; the process is not restarted; other containers stay healthy |

## Iteration report

After the checks, the lead agent writes `reports/i1-summary.md`: the result of
each check, the measured resources, all substitutions and deviations collected
from task reports, open change requests, and known limitations.
