# Plan lead-i7 (T-I7-00 .. T-I7-06)
Agent: lead, Claude Opus 5.5   Started: 2026-12-10   Branches: `integration/i7` (code), `records/i7` (records)

## Context collected
- Package 1.4.0 on `origin/integration/i7` 7caa240 (documentation repository main 7161a80; the prototype folder
  there is unchanged since 7161a80). Iteration 6 finished, `main` = 2b628e9. Read: `AGENTS.md` (diff to i6),
  `design-i7.md`, `acceptance-i7.md`, `market-structure.md`, `verification-rules.md`, T-I7-00 .. 06, the contract
  diff, `test-context.md` (documentation repository).
- Tooling: collector `LOAD_TAG=i7` (pid 1766, `~/.claude/dev-monitoring/load-2026-12-10-i7.csv`), `make
  load-wait-critical` and `make usage-wait-stop` in the background (logs in the lead's session scratchpad). Usage 2 %,
  disk 9.8 GB free (82 %), load 0.3, 5.9 GiB RAM.
- AC-I7-16: `make contracts` on 7caa240: exit 0, `failures: 0` (`/tmp/ta-i7/T-I7-00/contracts.log`).
- Catalogue rows of the 24 new ids and the AC-I3-02 wording: `integration/i7` b08948b, push CI 48493389347 green.
  `make acceptance-selftest`: the catalogue checks pass; 1 failure, the contract-set pin 1.3.0 (finding 1,
  CR-T-I7-00-1, question to the owner). `docs/acceptance-i3.md` already has the new AC-I3-02 wording (package).
- Prototype: `prototype/` on `records/i7` (`levels.py`, `levels-and-liquidity.md`, `.html`, and, as sources of the
  sets, `test-context.md`, `clarifications.md`; finding 2).

### Facts of the code (lead's own, base `integration/i7` b08948b)
- `strategy-outcomes` (design-i7 asks the lead to re-check): `StrategyEventMessageParser` checks exact fields of the
  payload and `content`, but `details` goes to `EventDetails::fromDecoded`, which validates only `instrument`,
  `timeframe` (a known code) and the decimal attributes and keeps unknown ones as received; `event_time` is stored as
  received. Rule 5 and the marker fields need no change there: **no CR**.
- `strategy-management`: `KnownStrategies` reads `KNOWN_STRATEGY_IDS` (compose default: the five demos), also
  `DEFAULT_STRATEGY_ID`, `DEFAULT_STRATEGY_TIMEFRAME` (`deploy/compose.yaml` lines ~417, ~464, `.env.example`). A
  stack with `market-structure` sets `KNOWN_STRATEGY_IDS=...,market-structure` by environment: no code change, no
  `deploy/` change: **no CR**.
- `strategy-execution`: `Strategy(strategy_id, timeframe, extra_timeframes, history: Mapping[Timeframe, int])`,
  `on_candle(candle, context) -> list[EventDraft]` on closed main candles; `RunLoop` subscribes and buffers, `WarmUp.fill`
  reads `history[tf]` newest closed candles per timeframe via `CandleHistory.closed_candles` (REST
  `GET /api/v1/candles` of market-data), emits nothing; `KafkaLiveCandleSource` drops `candle.updated`
  (`not candle.is_closed`); `EventDetails` is a frozen dataclass with `instrument`, `timeframe`, `price`,
  `stop_loss`, `take_profit` only; `event_message_encoder.py` encodes them. `Candle` has `is_closed` and `sequence`.
- `market-data`: `entrypoints/service.go` `Run` logs `service started` after migrations, `ingestor.Prepare` and the
  start of the server and feed goroutines; the line does not reach the log (AC-I6-08 used `history found,
  resuming`). The cause is for brief T-I7-02-1 to find. `/internal/v1/imported-candles` exists (limit max 5000,
  replay mode only).
- `gateway`: `StreamMessageParsers.ts` `routeOf` builds the route of an event from `details.instrument` and
  `details.timeframe` (`Subscription.of('strategy_events', instrument, timeframe)`).
- `web`: `MarketFeed.ts` subscribes `strategy_events` with the timeframe of the latest run; marker code in
  `domain/` (`ChartState`, `MarkerLayout`, `MarkerAppearance`, `PlacedMarker`, `EventLog`, `StrategyEvent`) and
  `ui/chart/LightweightChartAdapter.ts`.
- Tools: dev stack `tools/stack/` (`dev-stack.mk`, `devstack/` Python, `dev-apply/`, README "One service has one
  agent at a time" without a registry); `make acceptance-dev` runs in `ta-test-<set>`, not in `ta-dev`. Load monitor
  `tools/load-monitor/` default tag `i5` (README lines 20, 48).

## Requirements -> briefs (traceability)
| Requirement | Brief(s) |
| --- | --- |
| design "Tools" 1 (registry), AC-I7-03, NC-I7-04 | T-I7-01-1 |
| design "Tools" 2 (default tag), AC-I7-04 | T-I7-01-2 |
| TD-10, AC-I7-01 | T-I7-02-1 (fix), T-I7-02-2 (check) |
| TD-10 widened by the owner (CR-T-I7-02-1, 2026-12-10): complete logs of `ta-dev` in a partial start | T-I7-02-3 |
| `TestMarketDataHistoryStreamRulesAndRestart` fails on the base (finding 4) | owner: technical debt, not this iteration |
| TD-11, AC-I7-02, AC-I3-02 wording | T-I7-02-2 |
| MS-1 .. MS-3, MS-5 .. MS-19 (levels, erasing, kinds, liquidity, trend, pairs) | T-I7-03-2 (code), T-I7-03-1 (sets 1-6), T-I7-03-3 (check on sets) |
| MS-20, MS-21, MS-23 (threshold, ATR 14 x 1.5 settings) | T-I7-03-2 (calculator), T-I7-04-2 (per-timeframe update in the run) |
| MS-27, MS-38, MS-39, MS-41, MS-42 (storage, marker events, domain part), AC-I7-06 | T-I7-03-2, T-I7-03-1 (set 10) |
| MS-6, NC-I7-02 (older version dropped) | T-I7-03-2 (domain), T-I7-04-2 (run) |
| MS-4, MS-28, design s-e item 5 (strategy `market-structure`, M1 + M3, M5, H1, catalogue) | T-I7-04-2 |
| design s-e item 1 (candle versions), AC-I7-07, NC-I7-05 | T-I7-04-1 |
| design s-e item 2, MS-40 (rule 5, marker fields in `EventDetails` and the encoder), AC-I7-08 | T-I7-04-1 (fields), T-I7-04-2 (times), T-I7-04-3 (set check) |
| design s-e item 3, MS-22, MS-24 .. MS-26, MS-37 (warm-up by time, imported candles, state at the end), AC-I7-09, NC-I7-03 | T-I7-04-1 (interface, adapters), T-I7-04-2 (module), T-I7-04-3 (set 9) |
| design s-e item 4, MS-29 .. MS-36 (synchronization, recovery, deadline, late versions, completeness, request log), AC-I7-10, AC-I7-11 | T-I7-04-2, T-I7-04-3 (sets 7, 8) |
| design s-e item 6 (pure domain) | T-I7-03-2, T-I7-04-2; `make boundaries-strategy-execution` |
| design s-e item 7, AC-I7-15 (memory 384 MiB) | T-I7-04-2 (estimate), T-I7-06 (measure) |
| gateway, AC-I7-12 | T-I7-05-1 (code), T-I7-05-3 (set check) |
| web, AC-I7-13, NC-I7-01 | T-I7-05-2 (code, unit tests), T-I7-05-3 (set checks) |
| AC-I7-14, 15, 17, 18, 19 | T-I7-06 (lead) |
| AC-I7-16 | T-I7-00: done |
| MS-19 (direction matters to later modules), deferred list | decision: nothing to build beyond keeping the trend in the state (MS-2) |

## Decisions of the lead (implementation level, design-i7 "Decisions of the implementation level")
1. **Domain vocabulary shared by T-I7-03-1 and T-I7-03-2** (so that the sets are written before the module): the
   domain of one timeframe takes one candle version with the minute it was produced in (the `open_time` of the M1
   candle of that moment) and returns an ordered list of **markup changes**: `level_fixed(side, price, extremum_minute)`,
   `level_erased(side, price, kind=touch|cross)`, `erase_kind_changed(side, price, touch->cross)`,
   `trend_set(direction)`, `trend_break(new_direction)`, `external_moved(price)`, `internal_fixed(price)`,
   `candidate_set(price)` / `candidate_moved(price)` / `candidate_reset`, `pair_opened(internal, external)`,
   `pair_closed(internal, external)`. Exact names and fields: brief T-I7-03-1 item "Format" (the module adopts them).
2. **Marker events** (MS-38 .. MS-42): `marker_id` = `<TF>:<kind>:<YYYYMMDDTHHMM of the extremum or the event>:<side or role>`
   (suggested form of the design): kinds `level`, `ext`, `int`, `cand`, `trend`; texts short with the timeframe:
   `H1 high` / `H1 low` (fixed level), `H1 high touched` / `H1 high crossed` (update), `H1 ext liq`, `H1 int liq`,
   `H1 candidate`, `H1 trend down` / `H1 trend up`, `trend break H1`. Listed in the report.
3. **Warm-up form** (design s-e item 3): a strategy that needs time-range warm-up declares it through a pure
   protocol of the domain (asked by the run: the first history requests from the start moment, further requests after
   each answer, the drafts of the state at the end); the demo strategies keep `history` counts and emit nothing during
   the warm-up. Brief T-I7-04-1 fixes the names.
4. **Synthetic sets** live as data files next to the tests of the module
   (`services/strategy-execution/tests/market_structure_sets/<nn>-<name>/`): `candles.csv` (versions),
   `set.json` (threshold, timeframe, what it checks), `expected.json` (changes per version), `README.md` (schematic
   chart and table for the owner).
5. **Prototype** lives on `records/i7` in `prototype/`; it is not in any write set.
6. Collector tag of this iteration: `i7`.

## Owner's approval of the expected markups (constraint 3)
| Step | When | Record |
| --- | --- | --- |
| Sets 1-6 and 10 (T-I7-03-1) sent to the owner as one question (milestone message) | when T-I7-03-1 reports | date and set ids here |
| Sets 7-9 (T-I7-04-3) sent the same way | when T-I7-04-3 reports its sets | date and set ids here |
| The module is checked on a set (T-I7-03-3, T-I7-04-3 tests) only after its approval | - | - |

| Set | Approved (date) | Notes |
| --- | --- | --- |
| 1 .. 6, 10 | sent 2026-12-10 13:50; APPROVED by the owner 2026-12-10 (evening session: "подтверждаю текущие наборы по свечам"), f6d0869 | branch task/T-I7-03-1 f6d0869, `services/strategy-execution/tests/market_structure_sets/*/README.md` |
| 7 .. 9 | sent 2026-12-10 evening; APPROVED by the owner 2026-12-10 ("апрув по наборам"); lead's handling of the open points: note B accepted, second half of row 2 by unit tests, sync lag of one minute confirmed, paging of imported-candles by an adapter test in stage B | branch task/T-I7-04-3 e9304e0 (local), `services/strategy-execution/tests/market_structure_sets/07-recovery`, `08-synchronization`, `09-warm-up-threshold`; rows 1-2 of MS-35 modelled by a late aggregate with a price the M1 versions lack (note B in README 07) |

## Order
| Brief | Model (reason) | Depends on | Parallel with | Write set | Heavy jobs (log) |
| --- | --- | --- | --- | --- | --- |
| T-I7-01-1 registry | sonnet (tool, standard, clear tests) | - | wave 1 | `tools/stack/**` (not `deploy/`), `Makefile` lines of the `dev-*` targets only if the registry needs a variable, `AGENTS.md` none | dev stack of `infra` + one service twice (`/tmp/ta-i7/T-I7-01-1/`) |
| T-I7-01-2 default tag | sonnet (small) | - | wave 1 | `tools/load-monitor/**` | none |
| T-I7-02-1 TD-10 | sonnet (one cause in Go) | - | wave 1 | `services/market-data/**` | `make test-market-data` |
| T-I7-03-1 sets 1-6, 10 | opus (markups derived by hand from the rules; errors cost an owner round) | - | wave 1 | `services/strategy-execution/tests/market_structure_sets/**` | none |
| T-I7-03-2 module domain | opus (hard) | - | wave 1 | `services/strategy-execution/domain/market_structure/**`, `services/strategy-execution/tests/unit/test_market_structure*.py` | `make test-strategy-execution` |
| T-I7-04-1 interface | opus (hard, demo strategies must not change) | - | wave 1 | `services/strategy-execution/` except `domain/market_structure/**`, `tests/market_structure_sets/**`, `tests/unit/test_market_structure*.py` | `make test-strategy-execution` incl. integration (`/tmp/ta-i7/T-I7-04-1/`) |
| T-I7-05-1 gateway | sonnet (one rule) | - | wave 1 | `services/gateway/**` | `make test-gateway` |
| T-I7-05-2 web | sonnet (standard) | - | wave 1 | `services/web/**` | `make test-web` |
| T-I7-01-V, 02-1 review | lead | reports | - | - | - |
| T-I7-02-2 TD-11 + AC-I7-01 check | sonnet | 01-1 merged, 02-1 done, CR-T-I7-00-1 answer | 03-3, 05-3 | `tests/acceptance/sets/market-data/**`, `tests/acceptance/CATALOG.md` (rows AC-I3-02, AC-I7-01, 02), `tests/acceptance/selftest/test_contracts.py` if the owner agrees | `make acceptance-dev SERVICE=market-data` (`/tmp/ta-i7/T-I7-02-2/`) |
| T-I7-03-3 module on sets | opus (not the author of 03-2) | owner approved sets 1-6, 10; 03-2 done | 02-2, 05-3 | `services/strategy-execution/tests/unit/test_market_structure_sets.py` | `make test-strategy-execution` |
| T-I7-04-2 run of the module | opus (hard) | 03-2, 04-1 merged into `task/T-I7-04` | 04-3 | `services/strategy-execution/` except sets dirs | `make test-strategy-execution` |
| T-I7-04-3 sets 7-9, AC-I7-08 | opus (not the author of 04-2) | 04-1; tests over 7-9 after approval and 04-2 | 04-2 | `services/strategy-execution/tests/market_structure_sets/07..09*`, `.../tests/unit/test_market_structure_run_sets.py`, `tests/acceptance/sets/strategy-execution/**`, CATALOG rows of its ids | `make acceptance-dev SERVICE=strategy-execution` |
| T-I7-05-3 set checks gateway, web | sonnet (not the author of 05-1, 05-2) | 05-1, 05-2, 01-1 merged | 02-2, 03-3 | `tests/acceptance/sets/gateway/**`, `tests/acceptance/sets/web/**`, CATALOG rows AC-I7-12, 13, NC-I7-01 | `make acceptance-dev SERVICE=gateway`, `SERVICE=web`, one at a time |
| verifiers T-I7-0x-V | haiku or sonnet (mechanical) | each task | - | none (`plans/` only) | repeat the task's commands |
| T-I7-06 | lead | all | - | records | AC-I7-14 .. 19 |

Wave 1 starts together (AGENTS.md "Context economy" item 14): no wave-1 brief uses the dev stack except T-I7-01-1,
which is the only user before its own merge (constraint 2). Image builds one at a time: wave-1 briefs run only the
toolchain test targets; a brief that must build an image checks `docker ps` and the load first and notes it in its plan.

Branches: one branch per brief `task/T-I7-0x-n` from `integration/i7`, worktree `../ta-worktrees/T-I7-0x-n`;
PR per task (`task/T-I7-0x`) into `integration/i7`, merged one at a time after CI green and the verifier.

## Who reviews the substance
The lead: every report (diff of the write set, the requirements of its section), the expected markups before they go
to the owner (rules, not prototype), the vocabulary of 03-1 against the code of 03-2, the demo-strategy equivalence of
04-1, the memory estimate of 04-2. The owner: the expected markups, AC-I7-19.

## Risks
- The markups of the sets are wrong (derived by hand): the lead reviews them against `market-structure.md` before
  the owner; a disagreement of the module and an approved markup is resolved by the lead with the rule text and, if
  the rule is unclear, a CR.
- Memory of the module over a month of M1/M3/M5/H1 in 384 MiB: 04-2 estimates and measures in a unit benchmark; a
  breach is a CR with the measurement (constraint 7).
- `market-data` start line (TD-10) cause unknown; if it needs a change outside `services/market-data`, a CR.
- AC-I3-09 (TD-2) intermittent: recorded and the run repeated once.
- Wave 1 has 8 agents: the load monitor (rule 6) pauses the heaviest when critical.

## Checklist (design-i7, "Planning duty of the lead", item 7)
- [x] every `MS-n` and requirement maps to a brief or a decision (table above; MS-19: decision).
- [x] no two parallel briefs share a path (wave 1: tools/stack, tools/load-monitor, market-data, the three disjoint
  parts of strategy-execution, gateway, web).
- [x] each brief fits one agent's context; T-I7-03 and T-I7-04 are split by the hints of the design.
- [x] every heavy job has a log path (`/tmp/ta-i7/<brief>/`) and a place in the order.
- [x] every new id has its row (b08948b) and a brief that refines it (Notes column of each row).
- [x] the "How to check" columns read: no action needs the owner's consent; none depends on a cache. AC-I7-15 and 19
  need the whole dev stack alone (T-I7-06).
- [x] sets and markups by agents that do not write the module (03-1, 04-3 vs 03-2, 04-2); approval step above.
- [x] substance reviewer named (above).

## Steps
- [x] 0. Tooling (collector i7, monitor, usage wait, `records/i7`, findings, push log) - done 2026-12-10
- [x] 1. Prototype to `records/i7` - done 2026-12-10
- [x] 2. Catalogue rows, AC-I3-02 wording - done 2026-12-10 (b08948b); note: the self-test pin, CR-T-I7-00-1
- [x] 3. Collect facts - done 2026-12-10
- [x] 4-7. Plan, order, briefs, checklist - done 2026-12-10
- [x] 8. Start wave 1 - done 2026-12-10
- [x] 9. Owner: CR-T-I7-00-1; approvals of the markups - done 2026-12-11; note: AC-I7-19 repeat confirmed after PR #92, reports written

## Deviations
Step 2: the self-test fails on the contract pin (finding 1); the catalogue checks pass.

## T-I7-06 facts (lead, 2026-12-10 evening)
- Real history for AC-I7-15, 18, 19: `HISTDATA_DIR=/mnt/utm/histdata/merged` (files `<PAIR>_M1_utc.csv`, seven pairs); raw zips under `/mnt/utm/histdata/<PAIR>/`.
- Order: AC-I7-14 (T-I7-06-1, runner, Sonnet) -> AC-I7-15 and 18 (one replay stack, one pair) -> AC-I7-19 (owner) and AC-I7-17 (diff) -> reports.
