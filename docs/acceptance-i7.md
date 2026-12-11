# Acceptance, iteration 7

Goes to `/docs/acceptance-i7.md` of the development repository, next to `/docs/acceptance.md`,
`/docs/acceptance-i3.md` .. `/docs/acceptance-i6.md`, which stay. Protected.

Iteration 7 is accepted when every automated check below passes, the owner has approved the expected markups of
the synthetic sets (before the module was checked on them), the owner has done the live check AC-I7-19, and the
owner accepts the iteration by its report.

**Only the affected services are accepted** (the owner's decision for this iteration): the dev acceptance
(`make acceptance-dev SERVICE=<service>`, D-080 item 5) of `market-data`, `strategy-execution`, `gateway` and `web`.
`strategy-management` and `strategy-outcomes` do not change in code and are not run; neither are the system set,
`make acceptance-all` and the prod acceptance (`design.md`, "Which checks run when").

The command names below are suggestions; the lead may rename them and the report lists the real names. **Every id
below is a new id: each needs a row in `tests/acceptance/CATALOG.md`**, added by the first task of the iteration
(T-I7-00, D-092 item 1) with its kind (`behaviour`, `prod`, `dev`, `tool`, `manual`); the brief that writes the
check refines its row. Every "How to check" has no action that needs the owner's consent and does not depend on
the state of a cache.

## Checks

| ID | Where | What is checked | How to check | Pass condition |
| --- | --- | --- | --- | --- |
| AC-I7-01 | T-I7-02 | TD-10: the start line of `market-data` | The dev acceptance of `market-data`; a check in its set that reads the log of the started service (`docker logs` of the container of the set) | One JSON line with `"message":"service started"` and level `info` after the start, before the first request is served; the other lines of the log are as before |
| AC-I7-02 | T-I7-02 | TD-11: the split of the test of AC-I3-02 | `make acceptance-selftest`; `grep` of the markers of the two tests; the dev acceptance of `market-data` | Two tests replace one: the import behaviour (idempotent, replace) with the kind `behaviour`, the memory limit of the image with the kind `prod`; the behaviour test runs and passes in the dev acceptance of `market-data`; the prod test does not run there; the row AC-I3-02 has the new wording below |
| AC-I7-03 | T-I7-01 | The registry of the dev stack | Two agents (two worktrees, two `AGENT` values or as the tool names them) start one service each; the second asks for the service of the first; the process of the first is ended; the status command; the second leaves | The registry lists agent, service, time; the busy service is refused to the second agent (non-zero exit, names the owner of the service), nothing is restarted; the entry of the ended agent is removed by the check; when the last agent leaves, `dev-down` runs; the infrastructure containers are shared, not started twice; the unit tests of the tool pass |
| AC-I7-04 | T-I7-01 | The default tag of the collector | `make load-collector-start` without `LOAD_TAG`, then `make load-collector-status`; the README of the tool | The file name has a tag that names no iteration; the README says that the plan of the lead sets the iteration's tag; with `LOAD_TAG=i7` the file has `i7` |
| AC-I7-05 | T-I7-03 | The rules of the markup on the synthetic sets 1-6 | The tests of the module over the data files of sets 1 (first trend down), 2 (first trend up), 3 (trend break and back, pairs after a break), 4 (erasing: touch, cross, erasing a new level, a gap over several levels), 5 (moves inside a candle), 6 (the original scheme of 126 candles) | For every set the produced markup equals the expected markup **approved by the owner** (fixed levels, erasings with their kind, changes of liquidity, the trend and its breaks with the timeframe, the pairs and whether each is closed), version by version; the approval (date, set) is in the plan of the lead; the tests were written by an agent that did not write the module |
| AC-I7-06 | T-I7-03 | Storage and events (set 10, domain part) | The tests of the module over set 10 | H1 kept whole; M5 and M3 only for the last 4 closed pairs of H1; a level of M5 or M3 that leaves the storage gets a `hide`; no `hide` for H1; each level's marker is created at the minute of its extremum, its erasing is an `update` of the same `marker_id`; a moving liquidity is `hide` + `create` under a new id; only closed pairs are counted |
| AC-I7-07 | T-I7-04 | Candle versions to a strategy, demo strategies unchanged | The unit and integration tests of `strategy-execution`; the dev acceptance of `strategy-execution` (its existing checks of the demo strategies) | A strategy that declares versions receives every `candle.updated` and `candle.closed` of its timeframes in the order of the topic; the five demo strategies receive what they received before and produce the same events on a recorded stream (same `event_time`, `details.timeframe`, text, sequence) |
| AC-I7-08 | T-I7-04 | Time and timeframe of events, marker fields | The dev acceptance of `strategy-execution`: a run of `market-structure` on a synthetic stream; the events from `strategy.events.v1` validated against the 1.4.0 schema | Every event validates; `event_time` is the minute of the event (MS-39, MS-40), `details.timeframe` is H1, M5 or M3 as the event relates; `marker_id` and `marker_action` present on every event of the module |
| AC-I7-09 | T-I7-04 | Warm-up and threshold (set 9) | The tests over set 9; a run in replay mode with a known history | ATR 14 and multiplier 1.5 per timeframe, updated only at a new candle of the timeframe; H1 warmed up on the month before the start; M5 and M3 from the earliest level of the last two closed H1 pairs (the whole month when there are fewer); in replay mode the history comes from `/internal/v1/imported-candles` (paged by 5000); the warm-up requests are marked apart in the log of history requests; at the end of the warm-up the stored state is emitted as `create` events with the minute of each extremum, and no change of the warm-up is emitted |
| AC-I7-10 | T-I7-04 | Recovery and late versions (set 7) | The tests over set 7: a stream with a missing version, a lost M1 range, and each row of the table of MS-35, with the switch on and off | A missed version is rebuilt from lower candles after the deadline (2/3 of the interval, a setting); a lost range is requested from the history of `market-data`; each row of the table gives its action; with the switch off the late versions are skipped and the recovery still works; the log of history requests has every field of MS-34; the completeness control knows a real from a restored version |
| AC-I7-11 | T-I7-04 | Synchronized timeframes (set 8) | The tests over set 8 | The markups of H1, M5 and M3 reflect one moment; while a gap is not recovered no state past it is given out |
| AC-I7-12 | T-I7-05 | `gateway` matches events by instrument | The dev acceptance of `gateway`: a subscription `strategy_events` with instrument X and timeframe M1; events of X with `details.timeframe` M1, M3, M5, H1, and an event of instrument Y | Every event of X arrives, whatever its `details.timeframe`; the event of Y does not |
| AC-I7-13 | T-I7-05 | `web` applies marker actions and shows the timeframe | The dev acceptance of `web` (its browser checks): a run whose events are `create` A, `create` B, `update` A, `hide` B, an event without action, live and after a reload | A is drawn on the candle of its `create` with the text of its `update`; B is not drawn; the event without action is a separate marker as before; the label of every drawn event shows its `details.timeframe`; the picture after a reload equals the live one |
| AC-I7-14 | T-I7-06 | Dev acceptance of the affected services | `make acceptance-dev SERVICE=market-data`, `strategy-execution`, `gateway`, `web` on the integrated code, one at a time | Each PASS (an AC-I3-09 failure is handled as `design.md` says); `strategy-management` and `strategy-outcomes` were not run |
| AC-I7-15 | T-I7-06 | Memory of `strategy-execution` | The whole dev stack in replay mode with `market-structure` over the whole period of one pair (or as long as the lead's plan sets, with the reason); the collector and `docker stats` of the container | The container stays inside 384 MiB with the peak in the report; no restart of the container |
| AC-I7-16 | T-I7-00 | Contracts 1.4.0 | `make contracts` on the first commit of `integration/i7` | Exit 0 |
| AC-I7-17 | T-I7-06 | The production images of the unchanged services | `git diff origin/main -- services/strategy-management services/strategy-outcomes deploy/compose.yaml` | No change |
| AC-I7-18 | T-I7-06 | Data over the history (not a decision) | Runs of the module over the imported history of one pair: the fixations per candle on H1, M5, M3 with the multiplier 1.5 (and the values the lead adds); the deadline of 2/3 on the accelerated replay (`REPLAY_CANDLES_PER_SECOND` 5 and 0); the late versions on the accelerated replay | The report gives, per timeframe, the candles per fixation for each multiplier, the number of missed and late versions and recoveries at each speed; no setting is changed by the report: the owner decides |
| AC-I7-19 | T-I7-06 | **Live check by the owner** (kind `manual`) | The lead starts the whole dev stack in replay mode with `DEFAULT_STRATEGY_ID=market-structure`, `DEFAULT_STRATEGY_TIMEFRAME=M1`, starts a run, checks itself that markers of H1, M5 and M3 reached the page (a browser check of the `web` set, or the WebSocket), and gives the owner the address, the account and what to look at | The owner, in a browser: the chart shows the markers of the three timeframes with their timeframe in the label; a level's marker stands on the candle of its extremum and changes its text when erased (touch, cross); a liquidity marker moves (hidden and created anew); a trend break is shown with its timeframe; switching the chart timeframe keeps the markers in place; a reload shows the same picture. The owner's verdict goes into the report |

## Negative checks

| ID | Where | What is checked | How to check | Pass condition |
| --- | --- | --- | --- | --- |
| NC-I7-01 | T-I7-05 | Actions on an unknown or hidden marker | `web` tests: an `update` and a `hide` of a `marker_id` without `create`; an `update` after a `hide` | Nothing changes on the chart; the events are kept in the list of events; no error |
| NC-I7-02 | T-I7-03 | A version older than the current candle | The tests of the module: a stream with a version of an earlier `open_time` after a newer one | The older version is dropped; the markup is as without it |
| NC-I7-03 | T-I7-04 | Not enough history for the threshold | A run with less history than ATR 14 needs on one timeframe | The markup of that timeframe does not start; it starts when enough candles arrived from the live data; no event of that timeframe before that |
| NC-I7-04 | T-I7-01 | A busy service of the dev stack | The second agent of AC-I7-03 asks for the busy service with every command that changes a container (`dev-up`, `dev-apply`) | Every one refuses; the container of the first agent is not restarted (`State.StartedAt` unchanged) |
| NC-I7-05 | T-I7-04 | A demo strategy receives no versions | A demo strategy on a stream with `candle.updated` messages | It is called on closed candles of its main timeframe only, as before |

## AC-I3-02, new wording (TD-11)

Replaces the row of AC-I3-02 in `/docs/acceptance-i3.md` and its row in `CATALOG.md`. What is checked does not
change; it is split into two parts with their own tests and kinds:

| ID | What is checked | Pass condition |
| --- | --- | --- |
| AC-I3-02 | Import. Run `make import-histdata` with the fixture directory twice; then change one price of one row in a copy of the directory and run again; then run with `--replace`. (a) Behaviour of the import, kind `behaviour`. (b) Memory of the import container, kind `prod` | (a) First run: per-file counts equal the data rows of the files (inserted = rows read), one line per file, exit 0. Second run: every file `unchanged`, the table checksum is identical. Third: exactly one row `updated`. `--replace`: the rows of the instrument equal the file. `import_files` has one row per file with correct `sha256` and bounds. (b) Memory of the import container stays below its limit |

## Iteration report

The lead writes `reports/i7-summary.md`, `reports/i7-resources.md`, `reports/i7-findings.md` and, as it goes,
`reports/i7-pushes.md` (D-089 item 7):

- per task, the requirements (`MS-n` and the items of `design.md`) with the result against each;
- the owner's approvals of the expected markups (date, set) and the cases where the module and an approved markup
  disagreed, with how it was resolved;
- the texts of the markers and the form of `marker_id` that were chosen;
- the data of AC-I7-18 as data, not decisions;
- the peak memory of `strategy-execution` (AC-I7-15) and the load of the heavy jobs;
- the owner's verdict of AC-I7-19;
- every CI failure and manual re-run (D-069), every AC-I3-09 occurrence;
- a separate section for the cases where a real run found a defect that the self-tests missed (D-092 item 6);
- the open items and the change requests.
