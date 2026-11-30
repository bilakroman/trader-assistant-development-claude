# Acceptance, iteration 4

Goes to `/docs/acceptance-i4.md` of the development repository, next to
`/docs/acceptance.md` (iterations 1 and 2) and `/docs/acceptance-i3.md`, which
stay. Protected.

Iteration 4 is accepted when every check below passes, every earlier check
passes in its new set (AC-I4-07), and the owner confirms AC-I4-16. AC-I4-17
is listed first because its task comes first. The checks
live in the sets of `/tests/acceptance/sets/` (`design-i4.md`, "Acceptance
suite: sets"); the set of each check is named in the table.

## Test tooling

As in iteration 3, plus the service sets, the contract stubs and the selection
of `design-i4.md`. The fixtures of iteration 3 (`/tests/fixtures/histdata/`)
and the oracle are reused; the oracle gains `M3` with the same independent
code (not the services' code), written from `streams.md` rule 6.

## Stable selectors

Earlier selectors keep their meaning. New:

| `data-testid` | Element |
| --- | --- |
| `timeframe-M3` | Timeframe button, between `timeframe-M1` and `timeframe-M5`; active one has `aria-pressed="true"` |

## Checks

| ID | Set | Check | Pass condition |
| --- | --- | --- | --- |
| AC-I4-17 | gate | CI builds and cache (D-069). The runs of the iteration's pull requests; a run of an unchanged commit re-run by hand; the scratch branch with a broken toolchain build of T-I4-01; `make ci-cache-report`, `make ci-cache-clean` | A run whose Dockerfiles and lock files did not change downloads no toolchain package (every toolchain layer cached) and has no build failure; a broken build fails at the step `Build toolchain images` with the image named, the checks do not run, the log has no automatic retry; every manual re-run of the iteration is listed in `reports/i4-summary.md` with run id and cause; the job summary shows the cache usage; `make ci-cache-clean` without `CONFIRM=1` deletes nothing |
| AC-I4-01 | gate | Dependency audit and CI actions. `make audit`; the CI log of the last pull request of the iteration; `.github/workflows/*` | `make audit` exits 0; `symfony/*` packages of `strategy-management` and `strategy-outcomes` are at versions without known advisories (versions listed in the report); every `uses:` is pinned by a full commit hash and names a release that runs on Node.js 24; the CI log has no Node.js 20 deprecation warning |
| AC-I4-02 | system | Image names. `docker compose config` of the working project and of `ta-test`; run the system set and one service set; list images | Every service with `build:` has `image: trader-assistant/<service>:local`; the two projects resolve the same image names; after the runs no image named after a project (`ta-test-*`, `trader-assistant-<service>` without the `/`) was created by them; `make compose-check` fails on a copy of the Compose file without the `image:` of `gateway` (checked on a temporary copy, the real file is not changed) |
| AC-I4-03 | each service set | Isolation of a service set. Run each service set | The containers started are exactly the service under test (and its worker), the infrastructure of the `design-i4.md` table, the stubs of that table and the acceptance container; no other application service; no host port published |
| AC-I4-04 | selftest | Selection. `make acceptance-selftest` with the table of example changes | For each example the printed sets equal the expected ones: one service -> its set only; two services -> their two sets; `contracts/` -> all sets; `deploy/compose.yaml` -> all sets; a test of one set -> that set; documentation only -> none (and `make acceptance` exits 0 with `no acceptance set needed`); an unmapped path -> all sets with the reason `unmapped path`. `make acceptance-plan` prints the same as the selftest for the current working copy |
| AC-I4-05 | each set | Stopping. Run a set to the end; run a set with one check forced to fail (`ACCEPTANCE_FORCE_FAIL=1`, a switch of the runner used only by this check); interrupt a set with SIGINT during its checks; then start the system set | After each of the three runs no container, network or volume of that set's project remains; the run that was forced to fail exits non-zero and reports the forced failure; the system set starts afterwards on the test ports without manual cleaning; the working project is untouched (AC-I3-01 rule) |
| AC-I4-06 | selftest | Catalog. `make acceptance-selftest` | `CATALOG.md` lists every check id of `acceptance.md`, `acceptance-i3.md` and this file, each with its set and tests or its gate step; the self-check fails on a temporary copy of the catalog with one id removed and on a test that names an unknown id |
| AC-I4-07 | all | Earlier checks in the new sets. `make acceptance-all` from a clean state | Every check id of iterations 1 .. 3 that the catalog maps to a set passes there with its earlier pass condition; the run prints the duration of each set; the durations are recorded against the targets of `design-i4.md` |
| AC-I4-08 | market-data | M3 aggregation. Replay of the fixture to the end; `GET /api/v1/candles` for `M3`; `GET /internal/v1/imported-candles` for `M3`; `market.candles.v1` from the first message | The M3 candles equal the oracle exactly (gaps: an interval without M1 candles has no M3 candle; an M3 candle missing its last minute closes when a later M1 candle arrives or at the end of the data); every `open_time` has a minute divisible by 3; after each M1 message the aggregates follow in the order `M3`, `M5`, `M15`, `H1`; `sequence` strictly increases per key `<instrument>:M3`; public history of M3 stays within the cursor while the replay runs; the internal endpoint returns the oracle's M3 over the full range |
| AC-I4-09 | market-data | M3 in generator mode and after an upgrade. (a) Generator mode, empty store; (b) a store with M1, M5, M15 and H1 candles but no M3 (prepared by the test with the iteration 3 image, or by deleting the M3 rows with the service stopped), then start | (a) the history has 6000 M3 candles, contiguous, each equal to the aggregate of its three M1 candles; M3 messages are published with `candle.updated` versions and one `candle.closed` per candle. (b) after the start every M3 candle of the stored M1 period exists and equals the oracle; no M1 candle was changed and `sequence` of the other keys did not move back |
| AC-I4-10 | gateway | M3 through the gateway. With the stubs serving M3: `GET /api/v1/candles?timeframe=M3`; WebSocket subscription to `candles` on `M3`; M3 messages published to Kafka by the test | REST answers 200 with the stub's candles, validated against the contract; the subscription is accepted and the client receives exactly the published M3 candle versions in order; a subscription with an unknown timeframe (`M2`) is still rejected as in iteration 2 |
| AC-I4-11 | strategy-execution, strategy-management, strategy-outcomes | M3 in the strategy services. Start a run with a test configuration whose main timeframe is `M3` where the service allows it; send events with `details.timeframe` `M3` to `strategy-outcomes` | `strategy-management` accepts `DEFAULT_STRATEGY_TIMEFRAME=M3` (it becomes ready) and still refuses an unknown value such as `M2` (never ready, a log line at warning or above naming the variable); it does not compare the value with the strategy's main timeframe, which `strategy-execution` does at run start (D-075); `strategy-outcomes` stores and returns events with `details.timeframe` `M3`; `strategy-execution` subscribes, warms up and calls the strategy for `M3` keys (covered by its unit tests with a test strategy; the acceptance check verifies that a `run.start` with `timeframe` `M3` and a demo strategy is rejected with `start_rejected` because the main timeframe differs, not because `M3` is unknown) |
| AC-I4-12 | web | M3 on the page. Stub gateway serving the oracle's candles and events of `demo-h1-direction`; switch M1 -> M3 -> M5 -> M15 -> H1 -> M3; reload | `timeframe-M3` is between `timeframe-M1` and `timeframe-M5`, works and is remembered after the reload; each switch issues one `GET /api/v1/candles` and no events request; the chart's M3 candles equal the stub's; `marker-candle-times` on M3 are the M3 candles whose interval contains each `event_time` (an event at 10:05 on 10:03); `marker-types` and `marker-sides` as on the other timeframes |
| AC-I4-13 | system | M3 end to end. Replay of the fixture with `demo-h1-direction`, run started at the first candle, page open on M3 to the end | The page's M3 candles equal REST and the oracle; the run's events appear on M3 by the placement rule; switching to every other timeframe keeps the iteration 3 behaviour |
| AC-I4-14 | all | Contracts | `make contracts` exits 0 (set 1.3.0); every message, REST answer and WebSocket frame observed by the sets validates, including those produced by stubs; all examples of sets 1.0.0 .. 1.2.0 still validate |
| AC-I4-15 | gate | `make lint` (stack stopped); the lint step of the gate's `make acceptance-all` | `make lint` exits 0, including the boundary check for all services. The lint of the acceptance suite runs at the start of every set run and is covered by `make acceptance-all` at the iteration gate, not by `make lint` and not in CI (D-076) |
| AC-I4-16 | owner | Owner, manual: (a) start the working stack in replay mode on the real files, open the chart, switch to M3 and back, start `demo-h1-direction` and look at its events on M3; (b) in the development repository run `make acceptance-plan` for two example changes the lead prepares (one service; contracts) and look at the chosen sets; (c) read the list of images and the durations of the sets in `reports/i4-resources.md` | Owner confirms (a) M3 candles and events look right; (b) the selection matches the change; (c) no new duplicate images; the owner decides on deleting the old duplicates |

## Negative checks

| ID | Set | Check | Pass condition |
| --- | --- | --- | --- |
| NC-I4-01 | market-data | `MARKET_TIMEFRAMES=M1,M2` or `MARKET_TIMEFRAMES=M5` (without `M1`) | The service exits at start with a message naming the variable and the allowed values |
| NC-I4-02 | market-data | A stack with `MARKET_TIMEFRAMES=M1,M5,M15,H1` (without `M3`): `GET /api/v1/candles?timeframe=M3` | 404 `NOT_FOUND` as for any timeframe that is not served (D-035); nothing is published on `<instrument>:M3` |
| NC-I4-03 | selftest | `make acceptance-set SET=unknown` | Exits non-zero with the list of known sets; starts nothing |
| NC-I4-04 | each service set | A stub receives a request that violates the contract (injected by the test through the service's own input where possible, otherwise by sending it to the stub directly) | The check that owns the request fails with the contract violation in its message; the stub never answers a violating request with success |

## Iteration report

After the checks, the lead writes `reports/i4-summary.md` (results; the
CI build durations with a cold and a warm cache and every manual re-run of
CI with its cause; the mapping summary of the catalog: how many checks per set, which checks were
split or merged; durations of the sets against the targets and against
iteration 3; substitutions and deviations from the task reports; open change
requests; known limitations; the lead's view for iteration Strategy) and
`reports/i4-resources.md` (memory and load of each set and of the full run;
image list before and after, with sizes; disk).
