# Design, iteration 9

Goes to `/docs/design-i9.md` of the development repository, next to `/docs/design.md`, `/docs/design-i3.md` ..
`/docs/design-i8.md`, which stay as they are. Protected.

Iteration 9 starts from the code of iteration 8 on `main` of the development repository (`32c20fb`). Everything in
the earlier design files that this file does not change still holds. Where they differ, this file wins.

Owner decisions behind the iteration: the composition (technical debt TD-19 .. TD-23, backlog BL-6 .. BL-8, owner,
2026-12-14), D-106 (transcripts), D-095 (agents, logs, waiting), D-096 (tool descriptions).

## What changes, in one table

| Area | Change | Requirements |
| --- | --- | --- |
| Tools | BL-6: a command that writes a log entry and sets the time itself | "Log tool" |
| Tools | TD-22: `wait-sweep` does not report the readers of its own output | "Waiting tools" |
| Tools | TD-23: one tool waits for CI (`wait-for ci-run`), `ci-wait` is removed | "Waiting tools" |
| `market-data` | BL-8: pause and resume of the replay; TD-20: Go 1.26.12 | "Replay pause", "Go version" |
| `gateway`, `web` | BL-8: the two requests and the control on the page; TD-21: two checks of `web` | "Replay pause", "web checks" |
| `strategy-execution` | BL-7: the look of the markers of `market-structure`; TD-19: events after a lost range; a pause causes no incidents | "Markers of the module", "TD-19", "Replay pause" |
| Contracts | Set 1.6.0 | `contracts/README.md`, "Compatibility" |
| Agent rules | `AGENTS.md`: D-106, records in the iteration pull request, the log tool, one CI wait | `AGENTS.md` |

`strategy-management` and `strategy-outcomes` do not change: a pause is a state of the data source, not of a run,
and the marker fields are stored as received since contract set 1.5.0.

## Planning duty of the lead (T-I9-00)

As in iteration 8 (D-087, D-090, D-092, D-095):

0. Check the usage limit tracker and the load tracker, start the missing one (`LOAD_TAG=i9`); a failure is an
   incident and the owner is told. Propose to the owner the directory of the decision logs and wait for the
   answer. Create the branch `records/i9`, the findings file, the push log and the incident log.
1. Add the rows of `CATALOG.md` for every new id of `acceptance.md` and set the version pin of the contract set in
   the acceptance code to 1.6.0 (CR-T-I7-00-1).
2. Read the task files, the changed contracts and the code they concern. Note facts that differ from this package.
3. Plan each work item (`plans/lead-i9.md`), the order, the write sets, one brief per worker and verifying agent.
   For every acceptance check list the stubs and the old checks it depends on.
4. Check the plan (every requirement maps to a brief; parallel write sets do not overlap; every heavy job has a
   log path) and start a new session from the state file.

## Constraints on the order of work

| # | Constraint | Why |
| --- | --- | --- |
| 1 | T-I9-00 first, by the lead alone | Everything below is decided there |
| 2 | T-I9-01 and T-I9-02 (tools) come next; once accepted, the lead and the workers use them in this iteration | They serve the work of the agents |
| 3 | T-I9-05 (`gateway`, `web`) is accepted after T-I9-03 (`market-data`) | The page and the proxy stand on the requests |
| 4 | `contracts/**` and `deploy/**` are global settings: the contracts change only through this package, `deploy/` does not change | D-083, D-084 |
| 5 | Memory and CPU limits of the containers do not change | D-003, D-083 |
| 6 | Image builds and other heavy runs go one at a time | D-082 |
| 7 | Acceptance tests are written by agents that did not write the code they check | D-053 |
| 8 | The live check of the owner comes after every automated check has passed | AC-I9-19 |

## Log tool (BL-6)

Source: owner, 2026-12-12 (review of iteration 8: 35 of 41 entries of the lead had no time, workers wrote their
logs at the end from memory).

1. A `make` target (suggested `agent-log`) appends one entry to a log file that the caller names. The caller gives
   the author and the text; **the command sets the time** (UTC, seconds); there is no way to pass a time.
2. One format for every log and every agent, one line per entry: time, author, text. A text with line breaks or an
   empty text is refused.
3. Entries of several agents written at the same time are not lost or mixed. It works from a working copy of an
   agent as from the main one.
4. It serves the decision logs and the incident log (D-095). The rule of `AGENTS.md`: an entry is written by this
   command at the moment of the decision, not collected at the end.
5. All requirements to tools apply (D-096): result, exit codes, the common list, `make help`, a README,
   `make lint-tools`, `make test-tools`.

## Waiting tools

1. **TD-22.** `make wait-sweep DIR=<dir>` run in a pipeline (`... | tail -3`) reports the reader of its own output
   as a leftover (exit 6). Processes that read its output are not leftovers; real leftovers are still found and
   `KILL=1` still ends them. A test reproduces the pipeline.
2. **TD-23.** `wait-for ci-run` finds the run itself by a commit or by a pull request, as well as by a run id,
   waits until the run appears (for example right after a merge) and then until it ends. On failure it prints the
   failed jobs with their steps and the link of the run. The exit codes and the result line stay those of
   `wait-for`.
3. `ci-wait` (the `make` target and `tools/ci-wait`) is removed, with no short wrapper command (owner). The rules
   and documents of the tools that name it (`tools/README.md`, `tools/wait/AGENT-RULES.md`,
   `tools/elements/CI-RULES.md`, `make help`, the CI and boundary lists if they name it) use `wait-for`.

## Go version (TD-20)

`make audit` stops on GO-2026-7049, -7051, -7052 of `net/http` of go1.26.11. `market-data` and the tools that build
or scan it use the pinned go1.26.12. No other dependency is upgraded for this. If the scan still reports them or
another finding, it goes to the findings and to the owner.

## Replay pause (BL-8)

Owner, 2026-12-14: the pause stops the replay and the run; "Resume" continues from the candle where it stopped;
the control belongs to the replay and does not depend on a run; "Stop" ends only the run and does not lift the
pause; the pause is not remembered after a restart; only in replay mode (not in generator mode). Contracts:
`streams.md`, candles rule 10; `ws-protocol.md`, "Replay pause"; the OpenAPI documents.

1. **`market-data`.** The state of the source and the two requests. The pause takes effect at a minute boundary
   and is answered only when nothing more will be published. At speed `0` it works the same. On resume the pace
   counts from the resume: facts on `main` — the replay feed paces by `start + sent / speed`, so it would send
   the paused time in a burst, and it reads ahead into a buffer of 256 candles.
2. **`gateway`.** The two requests, with a session, proxied; the answers and error codes of the contract.
3. **`web`.** The control and the text of the paused state (the page is in English: suggested labels "Pause",
   "Resume", "Replay paused"). Facts on `main`: `SourceState` knows only `running` and `finished`.
4. **`strategy-execution`.** A pause longer than any deadline of a version makes no missed, late or restored
   version, no request to the history and no failure of the run; after the resume the events of the run are the
   same as without the pause. Facts on `main`: the module takes the current instant from the wall clock while no
   candle arrives (`StructureRun.on_moment`) and measures the interval between versions by `produced_at` of two
   M1 versions, which after a pause includes the pause. The lead checks in T-I9-00 whether code has to change,
   and what a run started during a pause shows until the resume.

## Markers of the module (BL-7)

`market-structure.md`, "Marker appearance" (MS-43 .. MS-47). No other strategy changes. Markers of one candle,
position and group are shown as one (contract 1.5.0): for example a level of H1 and a level of M5 on one M5 candle;
this is expected.

## TD-19

Found by reading the code, not reproduced: `StructureRun.on_history` calls `on_version` for the candles queued
while the history was read and drops the drafts it returns, which are no longer pending — their marker events are
never published. First a test that reproduces it, then the fix (owner, 2026-12-12): every event produced by the
queued versions is published, once, in order. If the test shows that nothing is lost, say so in the findings and
keep the test.

## web checks (TD-21)

Two cases of `ws-protocol.md`, "Marker presentation", get acceptance checks; if a check fails, the behaviour of
`web` is fixed (owner, 2026-12-12): (1) an `update` with an empty `marker_group` or an empty `marker_text` — the
empty string replaces the value and is drawn as absent (the group splits; the label falls back to `●`); (2) an
event with an unknown `details.timeframe` is drawn on every chart timeframe.

## Which checks run when (this iteration)

| Moment | What runs | Who |
| --- | --- | --- |
| A worker changes the code of a service | `make lint-<service>`, `make test-<service>`, `make boundaries-<service>` | worker; verifying agent |
| Work on a service is finished | The dev acceptance of that service, for `market-data`, `strategy-execution`, `gateway`, `web` | lead (by a verifying agent) |
| A worker changes a tool or the acceptance code | `make lint-tools`, `make test-tools`; for acceptance code `make acceptance-selftest` | worker; verifying agent |
| Integration | The dev acceptance of the four services, one at a time | lead |
| Iteration gate | The live check of the owner. No system set, no `make acceptance-all`, no prod acceptance, no dev acceptance of `strategy-management` or `strategy-outcomes` | lead |

The intermittent failure of AC-I3-09 (TD-2) is not a failure of this iteration if the same test fails the same way
on `main`; each occurrence goes to the findings and the run is repeated once.

## Resources

No container is added; limits and the memory budget do not change. The whole dev stack of the live check runs
alone on the host. The report gives the load of the heavy jobs.

## Decisions of the implementation level

The lead changes them without the owner if they do not touch an owner's decision; the report lists what changed.

| Topic | Decision |
| --- | --- |
| Contract version | 1.6.0; topic names stay |
| Requests of the pause | `POST /api/v1/source/pause`, `/resume`; idempotent; 409 in generator mode and after the end |
| Pause at a boundary | All versions of the last published minute go out before the answer |
| Colours | `#1E88E5`, `#FB8C00`, `#FDD835` (confirmed by the owner) |
| Labels of the control | English, as the rest of the page |
| Log entry | One line: UTC time, author, text |
