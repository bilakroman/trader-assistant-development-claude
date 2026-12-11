# Acceptance, iteration 3

Goes to `/docs/acceptance-i3.md` of the development repository, next to
`/docs/acceptance.md` of iteration 2, which stays. Protected.

Iteration 3 is accepted when every check below passes, the iteration 1 and 2
checks still pass (AC-I3-15), and the owner confirms AC-I3-17. The checks are
implemented in task T-I3-07 under `/tests/acceptance` next to the earlier
checks, and are protected from then on.

## Test tooling

As in iteration 2 (Playwright in a container on the compose network, a test
client validating every payload against `/contracts/schemas`, polling with
timeouts instead of fixed sleeps, throwaway account and secrets), plus:

- **Own project.** Every run uses its own Compose project `ta-test` with its own
  volumes, temporary secrets and ports offset by 10000 (`design-i3.md`, "Test
  stacks are separate from the working stack"). The suite never touches the
  working stack.
- **Fixture data.** `/tests/fixtures/histdata/` holds hand-made CSV files in the
  real format, produced by a deterministic script that is part of the fixture
  (the script is kept; the files are committed):
  - `EURUSD_M1_utc.csv`: about 2400 M1 rows starting on a Friday 2025-03-07 at
    20:00:00 UTC, covering at least: a normal stretch of 3 hours; a Friday
    close at 21:59 followed by the weekend gap and a Sunday open at 22:00; three
    different single missing minutes inside an M5 candle, one of them the first
    and one the last minute of the interval; a whole missing M5 interval
    (5 consecutive minutes) inside an hour; a missing hour (60 consecutive
    minutes); an hour whose last M5 interval is entirely missing; a row with
    `high == low`; prices with 5 decimals.
  - `GBPUSD_M1_utc.csv`: 300 rows, to check instrument selection.
  - `invalid/`: files with a bad header, a bad time, `high < low`, a duplicate
    time, descending time, a negative price.
- **Oracle.** The suite computes expected M5, M15 and H1 candles and the
  expected events of each strategy from the fixture with its own small,
  independent code (not the services' code), written from `streams.md` rule 6
  and the demo strategy table of `design-i3.md`.
- **Speed.** Unless a check says otherwise the test stack uses
  `REPLAY_CANDLES_PER_SECOND=100`; `T` below is 10 ms.
- **Fast and full sets.** `make acceptance` runs everything except the lines
  marked (R); `make acceptance-regression` runs the lines marked (R) and the
  iteration 1 and 2 checks. Target for the fast set: about 15 minutes.

## Stable selectors

Earlier selectors keep their meaning (`chart`, `marker-times`,
`marker-candle-times`, `marker-labels`, `synthetic-label`, `connection-status`,
`timeframe-*`, `run-state`, `run-start`, `run-stop`, `data-freshness`,
`time-zone`, `section-status-*`, `data-unavailable`, `login-*`, `logout`). New:

| `data-testid` | Element |
| --- | --- |
| `timeframe-H1` | Timeframe button; active one has `aria-pressed="true"` |
| `source-label` | Text `Synthetic data` or `Historical data (histdata)` followed by the instrument; attributes `data-source` (`synthetic` or `histdata`) and `data-instrument` |
| `replay-cursor` | Replay mode only: position text in UTC; attribute `data-time` with the ISO time of `cursor_time` |
| `replay-finished` | Visible only when the source state is `finished` |
| `marker-types` | Hidden element: the event type of each drawn event, in the order of `marker-times`, comma-separated |
| `marker-sides` | Hidden element: `above` or `below` for each drawn event in the same order |

`synthetic-label` is visible only for synthetic data. `data-freshness` stays
`fresh` after `replay-finished` appears.

## Checks

| ID | Check | Pass condition |
| --- | --- | --- |
| AC-I3-01 | Test stack separation. With a stack of the working project name created by the harness beforehand (only its volumes and a marker file in each volume are needed), run a complete `make acceptance` start, then `make clean-test` | `kafka-init` and `rabbitmq-init` exit 0 in the test project; the volumes of the working project are unchanged (same names, same marker contents, no added volume); a later `make up` of the working project with its own secrets reaches ready (kafka-init exits 0); test ports are the working ports plus 10000, all on `127.0.0.1`; `make clean-test` removes every `ta-test*` project and volume and no other |
| AC-I3-02 | Import. Run `make import-histdata` with the fixture directory twice; then change one price of one row in a copy of the directory and run again; then run with `--replace`. (a) Behaviour of the import, kind `behaviour`. (b) Memory of the import container, kind `prod` | (a) First run: per-file counts equal the data rows of the files (inserted = rows read), one line per file, exit 0. Second run: every file `unchanged`, the table checksum is identical. Third: exactly one row `updated`. `--replace`: the rows of the instrument equal the file. `import_files` has one row per file with correct `sha256` and bounds. (b) Memory of the import container stays below its limit |
| AC-I3-03 | Import failures. Run the import on each file of `invalid/` and with `HISTDATA_DIR` unset or not a directory; with the replay running | Every invalid file fails with a message naming the file and the line, nothing of it is stored, the other files of the same run are imported, the exit code is non-zero; the unset directory gives a clear message and no container starts; the import is refused while the replay of that instrument is `running` |
| AC-I3-04 | Replay start. Start the stack in replay mode on the fixture; read `GET /api/v1/source`, then `GET /api/v1/candles?instrument=EURUSD&timeframe=M1` while it runs | `mode` `replay`, `source` `histdata`, `instrument` `EURUSD`, `data_first_time` and `data_last_time` equal the fixture bounds; the first candle published is the first fixture row; every candle has `source` `histdata`, `is_closed` true and no `volume`; the number of M1 candles served equals the number published so far; the M1 candles served equal the fixture rows up to `cursor_time` (prices and times); the rate over 2 seconds is within 20 % of the configured rate |
| AC-I3-05 | History is limited to the cursor. While the replay runs, request M1, M5, M15 and H1 with `to` set after the end of the data and with no `to`; request `/internal/v1/imported-candles` for the same range | Public history never contains a candle with `open_time` later than `cursor_time`, and no M5, M15 or H1 candle contains minutes later than the cursor; the in-progress aggregate (if any) is `is_closed` false. The internal endpoint returns the full fixture range: M1 equals the fixture, M5, M15 and H1 equal the oracle; an unknown instrument gives 404 `NOT_FOUND`; the internal path is not served by the gateway or `web` and no container port for it is published |
| AC-I3-06 | Aggregation with gaps. After the replay is `finished`, compare M5, M15 and H1 of `GET /api/v1/candles` with the oracle | The set of candles is exactly the oracle's: every aggregate has the right `open`, `high`, `low`, `close`, `is_closed` true; an interval without M1 candles has no candle; the weekend gap and the missing hour appear as time gaps; the candle before a gap was closed by the arrival of the next candle, the last candles by the end of the data; no candle is open at the end |
| AC-I3-07 | Stream rules on `market.candles.v1`, recorded from the first message of the replay | Every message validates; `sequence` strictly increases per key; per key `open_time` is non-decreasing and a closed candle is never followed by an update of the same candle; M1 messages are all `candle.closed`; after each M1 message the aggregate messages of that minute follow in the order M5, M15, H1; a closed aggregate appears only after every M1 candle of its interval that exists in the data; nothing is published after the last candle's aggregates (wait 10 x T) |
| AC-I3-08 | End of data in the browser. Open the page on M5 and H1 before the replay ends and keep it open to the end | `replay-cursor` advances; at the end `replay-finished` is visible and `data-freshness` stays `fresh` for at least 10 s after the last candle; the chart's candles equal REST; `connection-status` `connected` |
| AC-I3-09 | Restart, `from-start` (default). With the replay about half way and an active run, restart `market-data` only | The first candle after the restart is the first fixture row; `sequence` of every key continues above the highest earlier value; the page performs a full load by itself (no manual reload) and ends with candles equal to REST; the active run becomes `failed` with reason `data_rewound`, `run-state` shows it, its stored events remain; a new run can be started and works |
| AC-I3-10 | Restart, `continue`. Start with `REPLAY_ON_RESTART=continue`, restart `market-data` at about half way, let it finish | No candle with `open_time` earlier than the cursor at the restart is published again as a new candle; `sequence` continues; the final stored M1, M5, M15 and H1 candles are identical to a run without restart (the oracle), including the aggregates that were open at the restart; `make replay-reset` with `market-data` stopped and a start afterwards begin at the first row |
| AC-I3-11 | Demo strategies (the first two in the fast set, the rest (R)). For each of `demo-h1-direction`, `demo-message`, then (R) `demo-buy`, `demo-sell`, `every-fifth-candle`: start the stack with `DEFAULT_STRATEGY_ID` set (only `strategy-management` and `market-data` restart between strategies), press `run-start` at the first candle, let the replay finish | The stored events of the run equal the oracle exactly: count, `sequence` 1..n, `type`, `content.text`, `event_time`, `details.price`, `stop_loss`, `take_profit`, `details.timeframe` `M5`, `details.instrument`; each event validates; `marker-times`, `marker-types` and `marker-sides` of the page equal the stored events (BUY below, SELL above, MESSAGE and MARKER above) on every timeframe M1, M5, M15, H1; each event type is seen at least once in the suite |
| AC-I3-12 | Warm-up and no look-ahead. With the replay paused by a low rate (`REPLAY_CANDLES_PER_SECOND=20`), start `demo-message` and `demo-h1-direction` about 90 minutes of data after the start, just before an hour boundary; then stop at the end | The first event of each run belongs to an H1 candle that closed after the run started; nothing is emitted for the H1 candle that was already closed at the start; `event_time` of every event is not earlier than the first candle of the run; the events equal the oracle computed as if the strategy had seen the H1 candles that were closed at the start as history and the candles from the start on as live data; no event uses an H1 candle that was still open at the time of the decision |
| AC-I3-13 | Interface for all timeframes. Open the page in replay mode; switch M1 -> M5 -> M15 -> H1 -> M1 | Each timeframe shows the candles of REST; `timeframe-H1` works and is remembered after a reload; `source-label` has `data-source` `histdata` and `data-instrument` `EURUSD` (`GBPUSD` in AC-I3-14); `synthetic-label` is not visible; gaps are not filled (no candle at a time the oracle does not have); `marker-candle-times` of the strategy events follows the rule of D-046 on H1 as well; each switch issues one `GET /api/v1/candles` and no events request |
| AC-I3-14 | One instrument per stack. Start a stack with `MARKET_INSTRUMENT=GBPUSD` on the fixture | The chart, `market-data`, the run (`POST /api/v1/runs` with `GBPUSD`) and the page use `GBPUSD`; `EURUSD` candles answer 404 `NOT_FOUND`; the run with `EURUSD` answers 404 `NOT_FOUND` |
| AC-I3-15 | Regression and generator mode (R). Generator mode with the default configuration; `make acceptance-regression` | All checks of `acceptance.md` of iteration 2 and of iteration 1 pass in generator mode, with these allowed differences only: the chart has `H1` as a fourth timeframe with at least 60 candles; `source-label` is also present with `data-source` `synthetic`; history is 18000 M1 candles. No assertion of the earlier checks is edited except the ones that name the timeframe list or the history size, which were updated in the protected suite by task T-I3-07 and listed in its report |
| AC-I3-16 | Contracts | `make contracts` exits 0 (set 1.2.0); every Kafka message, REST response and WebSocket frame observed in AC-I3-04..14 validates; all examples of sets 1.0.0 and 1.1.0 still validate |
| AC-I3-17 | Owner, manual: (a) start the stack in replay mode on the real files (`HISTDATA_DIR`, default speed), open the chart, watch candles M1 and M5 and H1 come in, switch timeframes; (b) run each of the five strategies in turn and look at `BUY`, `SELL`, `MESSAGE`, `MARKER` on the chart; (c) axis time zone: start once with `REPLAY_START_TIME=2025-01-15T00:00:00Z` (winter) and once with `2025-07-15T00:00:00Z` (summer), open the tooltip or REST for a candle, and compare its UTC `open_time` with the axis label | Owner confirms (a) and (b); in (c) the axis labels equal the UTC time plus the local offset of the browser's zone for that date (for `Europe/Kyiv` +2 h in winter, +3 h in summer), which closes the item left open in iteration 2 (AC-I2-18) |
| AC-I3-18 | Security and limits. `make compose-check`, `make audit`, ports and users as in AC-I2-14; the import container | Only the ports of `design.md` (and the `design-i3.md` variables) are published, on `127.0.0.1`; no container mounts the Docker socket; the import container mounts the data directory read-only, runs as non-root and reaches only PostgreSQL; `market-data` cannot read other services' databases (iteration 2 check unchanged); `make audit` exits 0 |
| AC-I3-19 | Real data smoke, run by the lead on the target laptop, not in the automated suite: `make import-histdata` of the seven real files (7 x about 695 000 rows), then 5 minutes of replay of EURUSD at the default speed with `demo-h1-direction` active | Rows imported per instrument equal the number of data lines of each file; time of the import is recorded (target under 90 s per file); a second run is all `unchanged`; the replay shows `source` `histdata`; at least one event of the run is stored; container memory stays within the limits; results and measured sizes go to `reports/i3-summary.md` and `reports/i3-resources.md` |
| AC-I3-20 | `make lint` (run separately, stack stopped) | Exit 0, including the boundary check for all services |

## Negative checks

| ID | Check | Pass condition |
| --- | --- | --- |
| NC-I3-01 | `MARKET_DATA_MODE=replay` with an empty `imported_candles` for the instrument | `market-data` logs the hint naming `make import-histdata` and exits with code 2; `make up` prints the hint; no other service becomes ready by mistake and nothing is published |
| NC-I3-02 | `REPLAY_START_TIME` later than the last imported candle | `market-data` becomes ready, `GET /api/v1/source` answers `finished` with no `cursor_time`, nothing is published, the page shows `replay-finished` |
| NC-I3-03 | `MARKET_DATA_MODE=other`, or `REPLAY_ON_RESTART=other`, or `REPLAY_CANDLES_PER_SECOND=-1` | The service exits at start with a message naming the variable |
| NC-I3-04 | `DEFAULT_STRATEGY_ID=unknown-strategy` | `strategy-management` never becomes ready; its log says which ids are known |
| NC-I3-05 | `GET /internal/v1/imported-candles` in generator mode; with a missing `from` or `to`; with a range returning more than the limit | 404 `NOT_FOUND`; 400 `VALIDATION_FAILED`; at most `limit` candles, the oldest first |
| NC-I3-06 | A run started on a timeframe that the stack does not serve (stack with `MARKET_TIMEFRAMES=M1,M5,M15` and `demo-message`) | The run becomes `failed` with reason `start_rejected`; `strategy-execution` stays healthy |
| NC-I3-07 | Kill the run process during the replay | As NC-I2-04: `failed` with `process_exited` within 10 s; the replay continues; a new start works |
| NC-I3-08 | Stop `gateway` for 10 x T during the replay and start it again | The page reconnects by itself; candles equal REST afterwards (AC-I2-10 rules); `replay-cursor` continues |

## Iteration report

After the checks, the lead agent writes `reports/i3-summary.md` (results,
substitutions and deviations from the task reports, open change requests,
known limitations, the lead's view for iteration 4) and `reports/i3-resources.md`
(measured memory, CPU, disk and import time against the iteration 2 figures).
