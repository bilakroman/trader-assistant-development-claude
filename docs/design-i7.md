# Design, iteration 7

Goes to `/docs/design-i7.md` of the development repository, next to `/docs/design.md`, `/docs/design-i3.md` ..
`/docs/design-i6.md`, which stay as they are. Protected.

Iteration 7 starts from the code of iteration 6 on `main` of the development repository. Everything in the earlier
design files that this file does not change still holds. Where they differ, this file wins.

The owner's decisions behind this iteration are D-094 (composition, contracts 1.4.0, acceptance of the affected
services only, the live check) and the module's clarifications (`market-structure.md`), D-092 (process
improvements of iteration 6) and D-093 (verification before a conclusion) of the documentation repository.

## What changes, in one table

| Area | Change | Requirements |
| --- | --- | --- |
| `market-data` | TD-10: the line `service started` reaches the log at start | "TD-10" below |
| Acceptance of `market-data` | TD-11: the test of AC-I3-02 is split into a behaviour test and a prod test | "TD-11" below |
| `strategy-execution` | The strategy interface receives candle versions; the time and timeframe of events by rule 5; marker fields; warm-up by time ranges; the strategy `market-structure` (main M1, extra M3, M5, H1) with the module, its recovery of gaps, late versions, log of history requests | `market-structure.md`, "strategy-execution" below |
| `gateway` | `strategy_events` matches events by instrument only | `contracts/ws-protocol.md` |
| `web` | All events of the run, the timeframe of an event in its label, the marker actions | `contracts/ws-protocol.md`, "Marker actions" |
| Contracts | Set 1.4.0: `strategy.events.v1` rules 5 and 6, `details.marker_id` and `details.marker_action`, matching of `strategy_events` | `contracts/README.md`, "Compatibility" |
| Tools | D-092 item 4: the registry of the users of the dev stack; D-092 item 2: the default tag of the load collector names no iteration | "Tools" below |
| Agent rules | `AGENTS.md` carries D-092 and D-093 | `AGENTS.md` |

`strategy-management`, `strategy-outcomes` and the infrastructure do not change in code. `strategy-outcomes` reads
`strategy.events.v1`; the change of rule 5 does not affect it (it stores `event_time` as received and checks only
that `details.timeframe` is a known timeframe; the new fields of `details` are kept as unknown fields were): the
lead re-checks this in T-I7-00 and files a change request if the code says otherwise.

## Planning duty of the lead (T-I7-00)

As in iteration 6 (D-087, D-090, D-092): the lead does this itself, before any worker starts.

0. **Start the iteration's tooling.** The load collector with the tag of this iteration (`LOAD_TAG=i7` until
   T-I7-01 changes the default; D-092 item 2) and the monitor; the branch `records/i7`, the findings file
   `reports/i7-findings.md` and the push log `reports/i7-pushes.md` on it (D-089).
1. **Hand over the prototype.** Copy the prototype files of the documentation repository
   (`docs/04-strategy/levels-and-liquidity/levels.py`, `levels-and-liquidity.md`, `levels-and-liquidity.html`) to
   `records/i7` under `records/i7/prototype/` (the owner's rule: the prototype is temporary data; it stays in the
   history of the repository, where it can be found, and is not part of the result of the iteration).
2. **Add the rows of `CATALOG.md` for every new id** of `acceptance.md` (D-092 item 1): the first task of the
   iteration adds them; each later brief refines the rows of its ids. AC-I3-02 gets its new wording (TD-11).
3. **Collect.** Read the task files, `market-structure.md`, the contracts that changed and the code they concern:
   `services/strategy-execution` (`domain/strategy.py`, `strategy_context.py`, `candle_windows.py`, `event_draft.py`,
   `application/run_loop.py`, `warm_up.py`, `candle_history.py`, `candle_source.py`, `entrypoints/strategy_catalog_factory.py`),
   `services/gateway/src/domain/StreamMessageParsers.ts` and the subscription code, `services/web/src/api/MarketFeed.ts`,
   `domain/MarkerLayout.ts`, `ChartState.ts`, `ui/chart/`, `services/market-data/entrypoints/service.go` and its logger
   setup, `tests/acceptance/sets/market-data/test_b_import.py`, `tests/acceptance/CATALOG.md`, `tools/stack/`,
   `tools/load-monitor/`. Note facts that differ from this package; a difference that changes a requirement is a
   change request.
4. **Plan each work item** in `plans/lead-i7.md`, one section per task: requirements with their sources (the `MS-n`
   numbers of `market-structure.md`, the items of this file), the current state in the lead's own short facts, the
   target state, the split into briefs, the verification plan with the heavy jobs marked, the risks.
5. **Decide the order** inside the constraints below: one table, each brief with what it depends on, what runs in
   parallel with it, its write set (paths and files, set from the code), its heavy jobs. Parallel briefs have
   write sets that do not overlap.
6. **Write one brief per worker** into `plans/briefs/<task-id>-<n>.md` (it starts with the link to
   `tools/wait/AGENT-RULES.md`), and one brief per verifying agent.
7. **Check the plan** before starting any worker:
   - every `MS-n` and every requirement of this file maps to a brief or to a recorded decision not to do it;
   - no two parallel briefs share a path in their write sets;
   - every brief fits in one agent's context, or is split along a natural border;
   - every heavy job has a log path and a place in the sequence;
   - every new id of `acceptance.md` has its row in `CATALOG.md` and a brief that refines it;
   - every "How to check" has been read for actions that need the owner's consent and for dependence on the cache;
   - the synthetic sets and their expected markups are written by an agent that does not write the module, and
     the plan has the owner's approval of the expected markups as a step before the module is checked on them;
   - the plan names who reviews the substance of each result.
8. **Start.** No message about the plan: the owner reads `plans/lead-i7.md`.

### Decomposition hints (not binding)

| Task | A likely split |
| --- | --- |
| T-I7-01 | (a) the registry of the dev stack; (b) the default tag of the collector. Independent |
| T-I7-02 | (a) TD-10 in `market-data`; (b) TD-11 in the acceptance code of `market-data`. Independent write sets |
| T-I7-03 | (a) the synthetic sets 1-6 and 10 with their expected markups (an agent that does not write the module); (b) the domain of the module: levels, liquidity, pairs, threshold, storage, events (pure code, no I/O). (a) and (b) in parallel; (b) is checked on (a) after the owner approved (a) |
| T-I7-04 | (a) the strategy interface: candle versions, rule 5, marker fields, time-range warm-up and imported candles, demo strategies unchanged; (b) the run of the module in the service: synchronization, recovery, deadline, late versions, completeness, log of history requests, the strategy `market-structure`; (c) the sets 7-9 (by an agent that does not write (b)). (a) before (b) |
| T-I7-05 | (a) `gateway` matching; (b) `web`: all events, timeframe label, marker actions. Independent |

## Constraints on the order of work

| # | Constraint | Why |
| --- | --- | --- |
| 1 | T-I7-00 first, by the lead alone | Everything below is decided there |
| 2 | T-I7-01 (a), the registry, is merged into `integration/i7` before two agents use the dev stack at once | D-092 item 4 |
| 3 | The domain of the module (T-I7-03 (b)) is checked on a synthetic set only after the owner approved the expected markup of that set | The owner's rule in `test-context.md`: the expected markup is derived from the rules and approved by the owner before the code is checked on it |
| 4 | T-I7-04 (b) uses the domain of T-I7-03 (b) and the interface of T-I7-04 (a) | Dependency of code |
| 5 | T-I7-05 needs only the contracts 1.4.0; it runs in parallel with T-I7-03 and T-I7-04 | The contract is the only shared thing |
| 6 | **`contracts/**` and `deploy/**` are global settings (D-083 item 6).** The contracts change only through this package (set 1.4.0, approved with it). The existing files of `deploy/` do not change; the dev stack selects the strategy and the market data mode with environment variables (`DEFAULT_STRATEGY_ID`, `DEFAULT_STRATEGY_TIMEFRAME`, `MARKET_DATA_MODE` and the replay variables). If a change of an existing file of `deploy/` seems needed, it is a change request to the owner | D-083 item 6, D-084 |
| 7 | The memory and CPU limits of the containers do not change (`strategy-execution`: 384 MiB, 1.0 CPU). If the module does not fit, it is a change request with the measured memory | Budget of D-003; D-083 item 7 |
| 8 | Image builds and other heavy runs go one at a time | D-082 item 5 |
| 9 | Acceptance tests and synthetic sets are written by agents that did not write the code they check | D-053 item 5 |

## TD-10: the start line of `market-data`

Owner's decision of 2026-12-09 (TD-10 of `plan.md`): a start line is **not** mandatory for the services and is not
part of a log contract; only `market-data` needs it now. Today the string `service started` is in the code
(`entrypoints/service.go`, `s.logger.Info("service started", ...)`) but does not reach the log; the check of
AC-I6-08 had to use another line (`history found, resuming`).

1. Find why the line does not reach the log (the lead's facts first) and fix it so that one JSON line with the
   message `service started` is written when the service is ready to serve, in the dev and in the prod image.
2. Nothing else of the log of `market-data` changes; the other services do not change.

## TD-11: the split of the test of AC-I3-02

`tests/acceptance/sets/market-data/test_b_import.py`, `test_AC_I3_02_import_idempotent_and_replace`, checks the
behaviour of the import (idempotent, replace) and the memory limit of 128 MiB of the image in one function; it has
the kind `prod`, so the dev run of `market-data` does not check the behaviour of the import.

1. Split it into two tests: the behaviour of the import (kind `behaviour`) and the memory limit of the image (kind
   `prod`). What each checks does not change.
2. The criterion AC-I3-02 gets the wording of `acceptance.md` ("AC-I3-02, new wording") in
   `/docs/acceptance-i3.md` and its row in `CATALOG.md`.

## strategy-execution

Requirements (sources: `market-structure.md`, `contracts/streams.md` rules 5 and 6, the clarifications):

1. **Candle versions to a strategy.** A strategy declares which candle messages it receives: as today (the closed
   candles of its main timeframe, with the context of closed candles of its extra timeframes) or every version
   (`candle.updated` and `candle.closed`) of its declared timeframes in the order of the topic. The demo
   strategies keep the first form and produce the same events as before (rule 5 of `strategy.events.v1`).
2. **Time and timeframe of an event** by rule 5: `event_time` is the `open_time` of the candle of the main
   timeframe to which the event relates; `details.timeframe` is the timeframe to which it relates. The internal
   type of the event details carries `marker_id` and `marker_action` (today it has a fixed set of fields).
3. **Warm-up by time.** Today a strategy declares a number of closed candles per timeframe and the warm-up emits
   nothing. The module needs a depth that depends on the data (MS-24: a month of H1; M5 and M3 from the earliest
   level of the last two closed pairs of H1), a threshold that waits for enough history (MS-22), the imported
   candles in replay mode (MS-37, up to 5000 per call), and the emission of its state at the end of the warm-up
   (MS-26). The form is the lead's choice; the demo strategies keep their declarations and their silence during
   the warm-up.
4. **The run of the module**: synchronization of the timeframes (MS-31), the deadline (MS-33, a setting), the
   recovery from lower candles and from the history (MS-32), the late versions with their switch (MS-35), the
   completeness control (MS-36), the log of history requests (MS-34), dropping an older version (MS-6).
5. **The strategy `market-structure`** in the catalogue of built-in strategies (one class and one line,
   `strategy_catalog_factory.py`), main timeframe M1, extra M3, M5, H1. It is selected in a stack with
   `DEFAULT_STRATEGY_ID=market-structure` and `DEFAULT_STRATEGY_TIMEFRAME=M1`; the list of known strategies of
   `strategy-management` comes from the same configuration (the lead checks how `KnownStrategies` gets its list; a
   code change of `strategy-management` would be a change request).
6. **Domain code** of the module stays pure (no I/O, no clock, no randomness, as the `Strategy` docstring says);
   object-oriented, by the code standards of `AGENTS.md`.
7. **Memory**: the module, the stores of MS-27 and the windows fit in the 384 MiB of the container on a replay of
   the whole period of one pair; the report gives the measured peak.

## gateway and web

By `contracts/ws-protocol.md` (1.4.0): `gateway` matches `strategy_events` by `details.instrument` only; the page
gets all events of the latest run, shows each with its `details.timeframe` in the label, applies `create`,
`update` and `hide` in the order of `sequence` for the REST load and the live flow alike, and keeps drawing a
`MARKER` without an action as a separate marker. A reload gives the same picture.

## Tools

1. **Registry of the dev stack** (D-092 item 4): the commands of the dev stack keep a registry of its users
   (agent, service, time). A service container belongs to one agent: a busy service is not given to a second agent;
   the entries of agents that are no longer running are removed by a check; the shared infrastructure and
   observability are reused; the last agent that leaves runs `dev-down`. The registry lives outside git.
2. **Default tag of the collector** (D-092 item 2): the default `LOAD_TAG` names no iteration; the plan of the lead
   sets the tag of the iteration.

## Which checks run when (this iteration)

| Moment | What runs | Who |
| --- | --- | --- |
| A worker changes the code of a service | `make lint-<service>`, `make test-<service>`, `make boundaries-<service>` of that service (D-083) | worker; the verifying agent repeats them |
| Work on a service is finished | **The dev acceptance of that service**: `make acceptance-dev SERVICE=<service>`, for `market-data`, `strategy-execution`, `gateway` and `web` only (D-080 item 5; the owner's decision for this iteration: only the affected services are accepted) | lead (by a verifying agent) |
| A worker changes a tool or the acceptance code | `make lint-tools`, `make test-tools`; for the acceptance code `make acceptance-selftest` and the style check | worker; the verifying agent |
| The contracts are copied (start of the iteration) | `make contracts` once (D-084) | lead |
| Integration (T-I7-06) | The dev acceptance of the four services on the integrated code, one at a time; the runs over the history (AC-I7-18); the preparation of the live check (AC-I7-19) | lead |
| Iteration gate | No system set, no `make acceptance-all`, no prod acceptance, no dev acceptance of `strategy-management` or `strategy-outcomes`, no general `make lint`, `make test`, `make audit`, `make compose-check`, `make contracts` (D-080, D-083 item 5, D-084 item 2) | lead |

A known intermittent failure of AC-I3-09 (TD-2) may show in the dev acceptance of `market-data`, `gateway`,
`strategy-execution` or `web` (it has tests in those sets). It is not a failure of this iteration if the same test
fails the same way on `main`; the lead records each occurrence in the findings with the run id and repeats the run
once.

## Resources

No container is added; the limits and the memory budget (3376 MiB) do not change. The host has 5.9 GiB: the whole dev
stack runs alone, not beside a second whole stack. The live check of AC-I7-19 needs the whole dev stack in replay
mode with the strategy `market-structure`. The collector records the host load for the whole iteration; the report
gives the peak and the average of each heavy job and the peak memory of `strategy-execution` during a replay.

## Decisions of the implementation level

Taken by the documentation agent as low-level; the lead changes them without the owner if they do not touch an
owner's decision. The report lists what the lead changed.

| Topic | Decision |
| --- | --- |
| Contract version | 1.4.0; the topic name stays `strategy.events.v1` (no message changes its shape); see `contracts/README.md`, "Compatibility" |
| Names of the marker fields | `details.marker_id` (strategy-chosen, unique within the run), `details.marker_action` (`create`, `update`, `hide`); no move action: hide and create anew |
| Form of a `marker_id` | Suggested `<timeframe>:<kind>:<UTC minute of the extremum>:<side>`, e.g. `H1:level:20260105T0504:high`; the lead may choose another stable form |
| Texts of the markers | Short, with the timeframe; the lead lists them in the report |
| Where the synthetic sets live | Data files next to the tests of the module; the lead decides the format; the expected markup of each set has a schematic chart and a table for the owner (`test-context.md`) |
| Strategy id | `market-structure` |
