# Design, iteration 3

Goes to `/docs/design-i3.md` of the development repository, next to the
iteration 2 `/docs/design.md` (which stays as it is). Protected.

Iteration 3 starts from the code of iteration 2 on `main` of the development
repository and extends it. Everything in `/docs/design.md` (and, through it,
iteration 1) that this file does not change still holds: layers, boundary
check, Makefile targets, container rules, secrets, administrator access,
observability. Where the two files differ, this file wins.

The owner's decisions behind this iteration are D-054 .. D-060 of the
documentation repository; the contract changes are in `contracts/` (set 1.2.0).

## What changes, in one table

| Area | Change |
| --- | --- |
| Data | `market-data` gets a second candle feed: replay of M1 candles imported from CSV files into PostgreSQL. The generator stays and is the default |
| Timeframes | `H1` aggregated from M1; aggregation tolerates gaps in the source |
| Import | One-shot, idempotent import command (`make import-histdata`) |
| Strategies | The `Strategy` interface gets a main and extra timeframes and a context; five demo strategies cover all four event types |
| Interface | `H1` button, drawing of `BUY`, `SELL`, `MESSAGE`, source label, replay state, chart instrument from configuration |
| Tests | Test stacks get their own Compose project, volumes and host ports; they can no longer break the working stack (`kafka-init` failure of iteration 2) |

No new container is added to the permanent stack; one one-shot container
(`market-data-import`) exists in the `tools` profile.

## Repository layout

New and changed entries only:

```
/deploy/
  compose.yaml              tools profile (market-data-import), ports and project name from variables
  .env.example              new variables of this file
  .env.replay.example       a ready replay configuration (copy to deploy/.env)
/services/
  market-data/
    cmd/import/             the import command (second binary of the same image)
    ...                     feed, aggregator, replay, source state (see below)
/tests/
  fixtures/histdata/        small CSV files for the acceptance suite (T-I3-07)
```

## Test stacks are separate from the working stack

Cause of the iteration 2 defect: the acceptance run and the working stack used
the same Compose project and therefore the same volumes; Kafka kept the
password of the acceptance run in its volume.

Rules:

1. The working stack uses project `trader-assistant` (default) and its
   volumes. Every test run (integration, outage tests, acceptance, measure
   scripts that start a stack) uses its own project `ta-test` (or `ta-test-<n>`
   for parallel runs), with throwaway secrets in a temporary directory, and
   therefore its own volumes. The project name is set by the Makefile
   target or runner script, never inherited from the shell.
2. A runner refuses to start when its project name equals the working project
   name or when `deploy/secrets` is the secrets directory in use.
3. Host ports are variables with the working values as defaults: `WEB_PORT`
   (8080), `GRAFANA_PORT` (3000), `PROMETHEUS_PORT` (9090), `RABBITMQ_UI_PORT`
   (15672), `POSTGRES_PORT` (5432), `REDIS_PORT` (6379), `KAFKA_ADMIN_PORT`
   (9094), `KAFKA_UI_PORT` (8081), `GELF_PORT` (12201). Test runs use the
   working value plus 10000 (`18080`, `13000`, ...). Docker's GELF logging
   driver address is read from `GELF_PORT`. All ports stay on `127.0.0.1`.
4. `make clean` removes the volumes of the project it runs for and nothing else.
   New `make clean-test` removes every project whose name starts with `ta-test`.
5. A test run does not stop, restart or modify the working stack. The two can
   run at the same time only if the host has the resources; the lead never
   starts both for heavy work (D-053).
6. `make compose-check` additionally verifies that no volume or container name
   is hard-coded (everything derives from the project name) and that ports come
   from the variables above with the stated defaults.

## Market data

### Configuration

Iteration 1 and 2 variables keep their meaning. New (defaults in `.env.example`):

| Variable | Default | Meaning |
| --- | --- | --- |
| `MARKET_DATA_MODE` | `generator` | `generator` or `replay` |
| `MARKET_INSTRUMENT` | `EURUSD` | The one instrument of the stack: generator instrument, replay instrument, instrument served by `strategy-management`, instrument of the chart. Replaces `GENERATOR_INSTRUMENT`, `SERVED_INSTRUMENTS` and the constant in `web`; the old names are removed |
| `MARKET_TIMEFRAMES` | `M1,M5,M15,H1` | Served timeframes |
| `GENERATOR_HISTORY_CANDLES` | `18000` | 300 H1 candles; first start with an empty store only. `GENERATOR_START_TIME` must now be aligned to 1 hour |
| `HISTDATA_DIR` | none | Host directory with the CSV files; mounted read-only at `/data/histdata`. Required by the import command only |
| `REPLAY_START_TIME` | the first imported candle | Replay starts at the first imported M1 candle with `open_time >= REPLAY_START_TIME` |
| `REPLAY_CANDLES_PER_SECOND` | `5` | M1 candles per second; `0` means no pauses (D-060) |
| `REPLAY_ON_RESTART` | `from-start` | `from-start` or `continue` (D-059) |

`DEFAULT_STRATEGY_ID` (management) selects the strategy of the stack (D-058);
`DEFAULT_STRATEGY_TIMEFRAME` stays `M5` and must equal the strategy's main
timeframe. `strategy-management` checks only that the value is a known
timeframe; a run whose timeframe differs from the strategy's main timeframe is
rejected by `strategy-execution` at run start with `start_rejected` (owner
decision D-075). `UPDATE_INTERVAL_MS` (web, set by Compose): in
generator mode `GENERATOR_CANDLE_INTERVAL_MS / GENERATOR_UPDATES_PER_CANDLE`,
in replay mode `1000 / REPLAY_CANDLES_PER_SECOND`; `FRESHNESS_FLOOR_MS` (web):
`0` in generator mode, `5000` in replay mode.

### Storage

Migrations of `market-data` (new, applied at start, never edited):

| Table | Content |
| --- | --- |
| `imported_candles` | `instrument`, `open_time`, `open`, `high`, `low`, `close` (`numeric`); primary key `(instrument, open_time)`. M1 only, as imported. Written only by the import command; read by the replay and by `GET /internal/v1/imported-candles` |
| `import_files` | One row per imported file: `file_name`, `size_bytes`, `sha256`, `rows`, `first_time`, `last_time`, `imported_at` |
| `candles` | As in iteration 2, plus nullable `volume`; the primary key becomes `(source, instrument, timeframe, open_time)` because the generator and histdata periods overlap. Holds what has been **published**: for a replay, only candles up to the cursor |
| `stream_sequences` | `(instrument, timeframe)` -> last assigned `sequence`, updated in the transaction that stores the candle. Sequences continue across restarts and across erasing a replay (streams.md rules 2 and 9), and are shared by all sources of the key |

Every query of the chart history reads `candles` of the active source only.
Because `candles` holds only published candles, the chart history is limited
to the replay cursor without any special case (D-055 (10)); the full period is
reachable only through `/internal/v1/imported-candles`, which the gateway does
not proxy.

### Import command (`make import-histdata`)

Second binary of the `market-data` image, started by the one-shot container
`market-data-import` (profile `tools`, 128 MiB, 0.5 CPU, under the
`market-data` database account, `HISTDATA_DIR` mounted read-only, no published
port). `make import-histdata` fails with a clear message when `HISTDATA_DIR` is
unset or not a directory.

1. Takes every file named `<INSTRUMENT>_M1_utc.csv` in `/data/histdata`
   (`INSTRUMENT` matches the instrument pattern of the contracts), or only the
   instruments listed in the optional `HISTDATA_INSTRUMENTS` (comma-separated).
2. Expected format: header `time_utc,open,high,low,close`; `time_utc` is
   `YYYY-MM-DD HH:MM:SS` in UTC, at a whole minute; prices are decimals with a
   dot; no volume column is required (an extra `volume` column is ignored).
   Rows are in ascending time order without duplicates. Minutes without trades
   and weekends are absent and stay absent.
3. A row that violates the format, the order, the OHLC relation
   (`low <= open, close <= high`) or has a non-positive price fails the file:
   its transaction is rolled back, the error names the file and the line, the
   command continues with the next file and exits non-zero at the end.
4. Idempotent: the file's `sha256` and size are compared with `import_files`;
   an unchanged file is skipped (`unchanged`). A changed or new file is loaded
   with `COPY` into a temporary table and merged with
   `INSERT ... ON CONFLICT (instrument, open_time) DO UPDATE ... WHERE` values
   differ, in one transaction. Running the command twice leaves the database
   byte-identical (checked by row count and a checksum over the table).
   Rows missing from a changed file are not deleted; `--replace` (flag of the
   command) deletes the instrument's rows first, in the same transaction.
5. Output, one line per file: instrument, rows read, inserted, updated,
   unchanged, first and last time; and a final line with totals. Memory stays
   within the container limit by streaming (no whole-file reads).
6. Expected volume: about 700 000 rows and 39 MB per instrument; a file loads in
   under 90 s on the target laptop.
7. Importing while the replay of the same instrument runs is refused (the
   command checks `GET /api/v1/source` of `market-data` and stops if the state
   is `running`); the owner stops the stack first.

### Aggregation with gaps

`Aggregator` (domain) keeps its iteration 2 behaviour and gains:

- `H1` (aligned to the full hour, UTC).
- Gap tolerance by the rules of `streams.md` (rules 4 and 6): an aggregated
  candle is closed when its last M1 slot closes, or - if that M1 candle does not
  exist - when an M1 candle of a later interval is fed in, or on `Flush()` (end
  of data). An interval without any M1 candle yields nothing.
- Order of publication after one M1 version: `M5`, `M15`, `H1`.
- `volume` of an aggregate is the sum of its M1 volumes when all have one,
  otherwise absent.

The generator (no gaps) produces exactly the iteration 2 results for `M5` and
`M15`; unit tests of iteration 2 for them stay unchanged.

### Candle feeds and replay

A new port `CandleFeed` (owned by the application layer) yields M1 candle
versions in order and pace. Adapters: `GeneratorFeed` (the iteration 1
generator) and `ReplayFeed`. `MARKET_DATA_MODE` selects one at start. The
application loop (store -> publish -> aggregate -> store -> publish) is the
same for both.

Replay behaviour:

1. Start: the instrument `MARKET_INSTRUMENT` must have rows in
   `imported_candles`; otherwise the process logs a clear error naming
   `make import-histdata` and exits with code 2.
2. With `REPLAY_ON_RESTART=from-start`: delete the `candles` rows of source
   `histdata` and this instrument (all timeframes), keep `stream_sequences`;
   the cursor is empty; the first candle is the first imported M1 candle with
   `open_time >= REPLAY_START_TIME`. With `continue`: the cursor is the
   `open_time` of the last M1 candle in `candles`; the next candle is the next
   imported one; the aggregates that were open at the restart are rebuilt from
   the stored M1 candles of their interval, then fed on. `continue` with no
   stored candles behaves as `from-start`.
3. Reading: batches of at most 1000 rows ordered by `open_time`.
4. Pace: `REPLAY_CANDLES_PER_SECOND` candles per second, scheduled from a
   monotonic clock (no drift accumulation); `0` means no pauses. An M1 candle
   is published as one `candle.closed` (no `candle.updated`, D-060).
5. Each M1 candle: store it in `candles` (`source = histdata`, new sequence),
   publish, feed the aggregator, store and publish the resulting M5, M15 and H1
   versions. `candles` therefore never contains a candle of the future of the
   cursor.
6. If no imported candle satisfies `REPLAY_START_TIME` the replay is `finished` from the start (no cursor, nothing published).
7. End: after the last imported candle `Flush()` closes the open aggregates,
   the state becomes `finished`, the process stays alive and ready, publishes
   nothing, and `GET /api/v1/source` says `finished`.
8. `GET /api/v1/source` is answered from memory (`cursor_time`, state) and the
   dataset bounds read once at start. `data_first_time` and `data_last_time`
   are the first and last imported M1 candles of the instrument.
9. Start-up for both modes: missing aggregated candles of the active source and
   instrument are built from the stored M1 candles (for example H1 after the
   upgrade from iteration 2). This never reads `imported_candles`.
10. Readiness in replay mode: database and migrations ready, imported data
   present, producer connected. No initial history is generated.

Aggregates are not pre-computed at import time: a replay publishes exactly the
versions a live stream would, and the stored aggregates are always consistent
with the cursor.

`GET /internal/v1/imported-candles` (closed candles only): M1 straight from
`imported_candles`; M5, M15 and H1 aggregated from imported M1 candles on the
fly with the same `Aggregator` (the range of one request is at most the limit
of 5000 candles of the requested timeframe). It is not used by any service in
iteration 3; acceptance checks it, and the historical run of iteration 4 or the
MVP will.

Metrics added: `replay_cursor_timestamp_seconds`, `replay_candles_published_total`,
`replay_finished` (0 or 1), `import_rows_total{result}` (written to the
`market-data-import` run's output only; the one-shot container exposes no
metrics). `last_closed_candle_age_seconds` is reported in generator mode only.

## strategy-execution (Python)

### Strategy interface

The domain interface changes (iteration 2 strategy and its tests are adapted;
the `Candle` value object gains an optional `volume`):

```python
class Strategy(ABC):
    id: str                                   # catalog id
    timeframe: Timeframe                      # main timeframe: the strategy decides on its closed candles
    extra_timeframes: tuple[Timeframe, ...]   # read-only context, e.g. (H1,)
    history: Mapping[Timeframe, int]          # closed candles needed per declared timeframe (warm-up depth)

    @abstractmethod
    def on_candle(self, candle: Candle, context: StrategyContext) -> list[EventDraft]:
        """Called once per closed candle of the main timeframe, in order."""
```

`StrategyContext` (domain, immutable view) offers `closed(timeframe, count)`
(newest last, at most `history[timeframe]` candles, for the main timeframe
including `candle` itself) and `latest_closed(timeframe)`. Asking for an
undeclared timeframe raises a domain error. The context only ever holds
**closed** candles that were closed before or at the moment of the call (no
look-ahead, `streams.md` events rule 4). A strategy has no access to I/O, time
or randomness other than through its arguments.

`EventDraft` already carries `type`, `text`, `event_time`, `price`,
`stop_loss`, `take_profit` (iteration 1). `event_time` is always the
`open_time` of the main candle passed to `on_candle`; `details.timeframe` is
the main timeframe.

### Run process

1. A run start with a `strategy_id` unknown to `StrategyCatalog`, or with a
   `timeframe` different from the strategy's main timeframe, is rejected
   (`start_rejected`).
2. Order in the run process: subscribe to `market.candles.v1` for the keys
   `<instrument>:<main>` and `<instrument>:<extra>` (one consumer, filtering
   keys) and buffer; then warm up through the new port `CandleHistory`
   (adapter `MarketDataHistoryClient`, `GET /api/v1/candles` of `market-data`
   with `limit = history[timeframe]`, closed candles only, for each declared
   timeframe; the endpoint is limited to the replay cursor by construction);
   then apply the buffered messages, dropping every candle whose `open_time` is
   not later than the last warm-up candle of its key. Warm-up fills the windows
   only: the strategy is **not** called for warm-up candles and emits nothing
   about the past. A 404 for a declared timeframe (not served) rejects the start.
3. In operation, only `candle.closed` messages are used. A closed extra
   candle is added to its window; a closed main candle is added to its window
   and `on_candle` is called. By the ordering rule 6 of `streams.md`, an extra
   candle that closed no later than the main candle has already been added.
4. A candle of a key whose `open_time` is earlier than the previous candle of
   that key is a rewind (`streams.md` rule 9): the run reports `failed` with
   reason `data_rewound` and ends. A candle with a later `open_time` than
   expected (a gap) is normal.
5. If the stream is `finished` the run just stays idle; it ends only on stop,
   SIGTERM or failure.
6. Configuration: `MARKET_DATA_URL` (new, the internal URL of `market-data`).
   The account needs no new broker rights.
7. Metrics added: `run_candles_processed_total{timeframe_role}` (`main` or
   `extra`; no identifiers as labels).

### Demo strategies

All run on `M5`; windows are filled by warm-up. `n` counts closed main candles
since the run started (the first one is 1). Prices are decimal strings; the
computations use exact decimals, rounded half-up to the number of decimal
places of the candle's `close`. Texts are fixed by this table because the
acceptance suite checks them.

| `id` | Extra | Event | Rule |
| --- | --- | --- | --- |
| `every-fifth-candle` | - | `MARKER` | Unchanged from iteration 2: when `n` is divisible by 5; text and details as in iteration 2 (the text is `n`) |
| `demo-buy` | - | `BUY` | When `n` is divisible by 12: text `BUY k`, where `k` = `n` / 12 as an integer (`BUY 1`, `BUY 2`, ...); `price` = `close`; `stop_loss` = `close` x 0.998; `take_profit` = `close` x 1.004 |
| `demo-sell` | - | `SELL` | When `n` is divisible by 12: text `SELL k`, where `k` = `n` / 12 as an integer (`SELL 1`, `SELL 2`, ...); `price` = `close`; `stop_loss` = `close` x 1.002; `take_profit` = `close` x 0.996 |
| `demo-message` | `H1` | `MESSAGE` | When `latest_closed(H1)` is a different candle than at the previous call: text `H1 closed: O <open> H <high> L <low> C <close>` of that H1 candle. The first call only remembers the H1 candle that is already in the window (nothing is emitted for it) |
| `demo-h1-direction` | `H1` | `BUY` or `SELL` | Same trigger as `demo-message`. If the new H1 candle has `close > open` emit `BUY`, if `close < open` emit `SELL`, if equal nothing; text `BUY: H1 up` or `SELL: H1 down`; `price` = `close` of the main candle; no stop or take-profit |

`history`: `every-fifth-candle`, `demo-buy`, `demo-sell`: `{M5: 1}`;
`demo-message`, `demo-h1-direction`: `{M5: 1, H1: 2}`. Registration is in the
catalog factory (`strategy_catalog_factory.py`): adding a strategy later means
adding a class and one registration line, not editing callers.

## strategy-management (PHP)

- `DEFAULT_STRATEGY_ID` must be one of the five ids above (`KNOWN_STRATEGY_IDS`,
  default list in `.env.example`; a later catalog replaces it in the MVP).
  An unknown id stops the service from becoming ready, with a clear log line.
- `SERVED_INSTRUMENTS` is derived from `MARKET_INSTRUMENT` by Compose.
- Nothing else changes: the run, the command and the REST are as in iteration 2.
  `GET /api/v1/runs/latest` and the stored run carry the demo strategy's id.

## gateway (TypeScript)

- New `GET /api/v1/source` (session required): proxy of `market-data`
  `GET /api/v1/source` with the correlation id; failure -> 502
  `UPSTREAM_UNAVAILABLE`.
- Everything that validates timeframes (REST candles, WebSocket subscriptions,
  candle and event relay) accepts `H1` by using the contract enum; nothing is
  hard-coded to `M1|M5|M15` or to `EURUSD`.
- Strategy events of every type are relayed to subscribers of `strategy_events`
  by the existing rule on `details.instrument` and `details.timeframe`.

## web (TypeScript, React)

Runtime configuration: the container writes `/config.json` at start from
`CHART_INSTRUMENT` (= `MARKET_INSTRUMENT`), `UPDATE_INTERVAL_MS`,
`FRESHNESS_FLOOR_MS`; the page reads it before anything else and refuses to
draw with a clear message if it is missing. The constant `EURUSD` in the code
is removed.

Changes:

1. Timeframe switcher gains `H1`; remembered timeframe and `data-timeframe`
   accept it. Default stays `M1`.
2. Event drawing by type (`ws-protocol.md`, "Event types"): `MarkerLayout`
   (domain) returns, per event, candle, side (below or above), shape and colour
   by type; unknown types are drawn as neutral circles. Tooltip text lists
   `price`, `stop_loss`, `take_profit` when present. Several events on one
   candle stay separate (rule of iteration 2, D-046).
3. Source label: `source-label` shows `Synthetic data` or
   `Historical data (histdata)` and the instrument, from the `source` of the
   candles and `GET /api/v1/source`. `synthetic-label` stays for synthetic data
   only. In replay mode the page also shows the replay position
   (`replay-cursor`, UTC text) and, when finished, `replay-finished`.
4. `GET /api/v1/source` is read with every full load and every 10 s.
5. Freshness: `delayed` when no candle of the chart's stream arrived for more
   than `max(FRESHNESS_FLOOR_MS, 3 x UPDATE_INTERVAL_MS)`; never `delayed` when
   the source is `finished` (shows `fresh` with the text kept at the last age
   frozen; selector rules in `acceptance.md`).
6. Rewind: a candle with an `open_time` earlier than the latest drawn candle of
   the stream triggers the full load (`ws-protocol.md`).
7. Gaps: candles are positioned by time of the charting library as-is; the page
   never inserts candles into gaps. Time zone display is unchanged (D-048,
   D-052); the manual axis check is repeated in the acceptance (AC-I3-17).

## Resources

| Item | Iteration 2 | Iteration 3 | Reason |
| --- | --- | --- | --- |
| `market-data` memory | 96 MiB | 128 MiB | Aggregation of three timeframes and replay batches |
| `postgres` memory | 320 MiB, `shared_buffers` 64 MB | 384 MiB, `shared_buffers` 96 MB | Imported period: about 4.9 million M1 rows for seven pairs and about 0.9 million published rows per replayed pair |
| Sum of memory limits of the 16 long-running containers | 3280 MiB | 3376 MiB | The two rows above |
| `market-data-import` | - | 128 MiB, 0.5 CPU, one-shot (not in the sum) | |

Disk: imported data about 0.6 GB for seven pairs plus indexes, a replayed pair
about 0.15 GB in `candles`; the Postgres volume stays under 2 GB. Measured at
the end of the iteration (`reports/i3-resources.md`). CPU: the replay at 5
candles per second is lighter than the generator with updates; at
`REPLAY_CANDLES_PER_SECOND=0` the stack is CPU-bound by design and is not part
of the load targets. The host load target is D-057 (average of a minute at most
4, peaks up to 5).

## Makefile targets

| Target | Does |
| --- | --- |
| `make import-histdata` | Runs the import command in the `tools` profile with `HISTDATA_DIR` mounted read-only. Flags through variables: `HISTDATA_INSTRUMENTS`, `IMPORT_ARGS` (for example `--replace`) |
| `make replay-reset` | Deletes the replayed candles (source `histdata`, `MARKET_INSTRUMENT`) so the next start begins from the start even with `REPLAY_ON_RESTART=continue`; keeps imported data and sequences. Refuses while `market-data` runs |
| `make clean-test` | Removes every `ta-test*` project, its volumes and temporary secrets |
| `make acceptance` | Runs the fast set of `acceptance-i3.md` (AC-I3-*) in a `ta-test` project, replay mode, the fixture files; target about 15 minutes |
| `make acceptance-regression` | Runs the iteration 1 and 2 acceptance checks (generator mode) in a `ta-test` project; run at the end of the iteration and after contract-affecting merges |

`make up`, `make down`, `make clean`, `make secrets`, `make set-password`,
`make admin-*`, `make audit`, `make lint`, `make test`, `make measure` keep
their meaning. `make up` in replay mode prints a hint when `market-data` exits
with code 2 (no imported data).

## Library substitutions

As in iterations 1 and 2.
