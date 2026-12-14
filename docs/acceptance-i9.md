# Acceptance, iteration 9

Goes to `/docs/acceptance-i9.md` of the development repository, next to `/docs/acceptance.md`,
`/docs/acceptance-i3.md` .. `/docs/acceptance-i8.md`, which stay. Protected.

Iteration 9 is accepted when every automated check below passes, the owner has done the live check (AC-I9-19) and
accepts the iteration by its report.

**Dev acceptance of the affected services only** (owner): `make acceptance-dev SERVICE=<service>` for
`market-data`, `strategy-execution`, `gateway`, `web`. No system set, no `make acceptance-all`, no prod
acceptance, no sets of `strategy-management` and `strategy-outcomes`.

The command names are suggestions; the report lists the real ones. **Every id below is new and needs a row in
`tests/acceptance/CATALOG.md`**, added in T-I9-00.

## Checks

| ID | Where | What is checked | How to check | Pass condition |
| --- | --- | --- | --- | --- |
| AC-I9-01 | T-I9-00 | Contracts 1.6.0 and the version pin | `make contracts`; `make acceptance-selftest` on the first commit | Both exit 0 |
| AC-I9-02 | T-I9-01 | The log tool | `make test-tools`; the target called twice and from two processes at once, from a worktree | Each entry is one line with a UTC time set by the command, the author and the text; none lost or mixed; described in the common list, `make help`, README |
| AC-I9-03 | T-I9-02 | `wait-sweep` in a pipeline (TD-22) | `make wait-sweep DIR=<empty worktree> \| tail -3` with `set -o pipefail`; the same with a process left in the directory | 0 and no process listed; then 6 with that process only; `KILL=1` ends it |
| AC-I9-04 | T-I9-02 | `wait-for ci-run` by commit and by pull request (TD-23) | `make test-tools` (fake GitHub: a run that appears late, success, failure); one real run by commit and one by pull request | Waits for the appearance and the end; a failure names jobs, steps and the link; exit codes of `wait-for` |
| AC-I9-05 | T-I9-02 | `ci-wait` is gone | `git grep -n "ci-wait"` outside `docs/`, `tasks/`, `reports/`, `plans/` | No target, no directory, no rule or list names it |
| AC-I9-06 | T-I9-03 | Go 1.26.12 (TD-20) | `make audit` | The Go scan passes; GO-2026-7049, -7051, -7052 are not reported; no other dependency changed |
| AC-I9-07 | T-I9-03 | Pause and resume of the replay | Dev acceptance of `market-data`: pause during a replay, watch 10 s, resume | 200 `paused`; no message on `market.candles.v1` and the same `cursor_time` for 10 s; after resume the next M1 candle follows the last one, `sequence` of each key without gap or repeat; a second pause or resume answers 200 |
| AC-I9-08 | T-I9-03 | No burst after a pause | The same, at the default speed: count M1 candles in 4 s after a resume that follows a pause of 20 s | Not more than speed x 4 s plus one second of speed |
| AC-I9-09 | T-I9-03 | The boundary of a pause | The same, several pauses, at the default speed and at `0` | At each pause the last published M1 candle has all the versions of M3, M5, H1 that belong to it |
| AC-I9-10 | T-I9-04 | Markers of the module (MS-43 .. MS-47) | Unit tests over the synthetic sets and the warm-up snapshot; the dev acceptance of `strategy-execution` | Every `create` has the fields of its row, high and low as MS-44, no `marker_text`; an erased level keeps them; texts, ids and actions as before; events validate by 1.6.0 |
| AC-I9-11 | T-I9-04 | TD-19 | Unit test: versions queued while a lost range is read | Every marker event of the queued versions is published once, in order; the test failed before the fix, or the findings say why nothing was lost |
| AC-I9-12 | T-I9-04 | A pause causes nothing in the module | A test with the clock: the same versions with and without a pause longer than any deadline; the dev acceptance | The same events; counters of missed, late and recovered versions do not grow; no request to the history; the run stays `running` |
| AC-I9-13 | T-I9-05 | The requests through `gateway` | Dev acceptance of `gateway` | With a session the answers of `market-data` are passed on, 409 included; an unreachable `market-data` gives 502 |
| AC-I9-14 | T-I9-05 | The control on the page | Dev acceptance of `web`: replay mode, pause, reload, a second page, resume | The control follows the state; the chart and markers stand while paused and go on after; "paused" is shown and not `delayed`; the reload shows the same; the second page shows the state within 15 s |
| AC-I9-15 | T-I9-05 | Pause and runs | The same: pause without a run; "Stop" while paused; start while paused; resume | The control is there without a run; "Stop" ends the run and the replay stays paused; the new run is not shown as failed and gets candles after the resume |
| AC-I9-16 | T-I9-03 | A restart forgets the pause | Dev acceptance of `market-data`: pause, restart the service | The state is `running` and candles are published by the restart rules (D-059) |
| AC-I9-17 | T-I9-05 | The two checks of TD-21 | Dev acceptance of `web` | Both pass |
| AC-I9-18 | T-I9-06 | Dev acceptance of the affected services | On the integrated code, one at a time | Each PASS |
| AC-I9-19 | T-I9-06 | **Live check by the owner** (kind `manual`) | The lead starts the whole dev stack in replay mode with `DEFAULT_STRATEGY_ID=market-structure`, `DEFAULT_STRATEGY_TIMEFRAME=M1`, starts a run, checks itself that markers reached the page and that the pause works, and gives the owner the address, the account and what to look at | The owner, in a browser: triangles of levels (blue) and of liquidity (orange), up under lows and down over highs, yellow `●` of the trend and its breaks, the description in the tooltip; "Pause" stops the chart and the markers, "Resume" goes on from the same place; "Stop" during a pause ends the run and the chart stays. The verdict goes into the report |
| AC-I9-20 | T-I9-06 | The archive of transcripts (D-106) | `ls transcripts/i9`; `git status --ignored transcripts` | The transcripts available of the sessions and agents of the iteration are there, git ignores them, the report gives the path and what is missing |

## Negative checks

| ID | Where | What is checked | How to check | Pass condition |
| --- | --- | --- | --- | --- |
| NC-I9-01 | T-I9-03 | Refused pauses | Pause and resume in generator mode and after `finished` | 409 `CONFLICT`, nothing changes |
| NC-I9-02 | T-I9-05 | No control where there is nothing to pause | Dev acceptance of `web`: generator mode; after `finished` | No control in generator mode; it cannot be used after the end |
| NC-I9-03 | T-I9-05 | A session is needed | Both requests to `gateway` without a session | 401, the replay goes on |
| NC-I9-04 | T-I9-01 | A bad log entry | The log tool with an empty text, a text with a line break, no log named | Non-zero exit with the reason; the file is unchanged |

## Iteration report

`reports/i9-summary.md`, `-resources.md`, `-findings.md`, `-pushes.md`, as before, and by D-095 the directory of
the decision logs, the collected logs and the incident log; the message that reports the iteration complete names
the directory. By D-106 the summary gives the path of `transcripts/i9` and what is missing there. The summary also
gives: the owner's verdict of AC-I9-19; whether TD-19 was reproduced; the result of `make audit`; every CI failure
and manual re-run; every occurrence of AC-I3-09; the cases where a real run found what the self-tests missed; open
items and change requests.
