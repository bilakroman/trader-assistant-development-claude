# Design, iteration 8

Goes to `/docs/design-i8.md` of the development repository, next to `/docs/design.md`, `/docs/design-i3.md` ..
`/docs/design-i7.md`, which stay as they are. Protected.

Iteration 8 starts from the code of iteration 7 on `main` of the development repository. Everything in the earlier
design files that this file does not change still holds. Where they differ, this file wins.

Owner decisions behind the iteration: D-105 (composition), D-101 (secrets), D-102 (messages to
the owner), D-104 (markers), D-096 (tool descriptions), D-095 (agents, logs, waiting).

## What changes, in one table

| Area | Change | Requirements |
| --- | --- | --- |
| Tools (all) | TD-18: every tool is described; one common list of tools | "Tool descriptions" |
| Secrets | BL-5: the directory `secrets/` with a split by environment | "Secrets" |
| Tools | BL-1: a tool that sends a message to the owner in Telegram | "Messages to the owner" |
| Dev stack | TD-16: `make dev-up` restarts a service of a running stack | "TD-16" |
| `market-data` | TD-12: the failing integration test; TD-15: log lines of REST requests | "market-data" |
| `strategy-execution` | TD-17: counters of late and missed versions and recoveries; the five marker fields of contract set 1.5.0 | "strategy-execution" |
| `web` | TD-13: position, group, symbol, short name, colour of markers; the acceptance checks of `web` follow the rules (CR-T-I7-06-2) | "web" |
| Contracts | Set 1.5.0 | `contracts/README.md`, "Compatibility" |
| Agent rules | `AGENTS.md` carries D-095, D-096, D-101, D-102 | `AGENTS.md` |

**No strategy changes** (owner): the market structure module and the demo strategies send none of the new marker
fields. So every `MARKER` on the chart gets the label `●` and its text is read in the tooltip; the owner expects
this.

`gateway`, `strategy-management` and `strategy-outcomes` are expected not to change in code. Checked on `main`
(`017cc0a`): `gateway` routes events by `details.instrument` and passes the payload on; `strategy-outcomes` keeps
unknown attributes of `details` as received (`EventDetails`). The lead re-checks in T-I8-00.

## Planning duty of the lead (T-I8-00)

As in iteration 7 (D-087, D-090, D-092), and by D-095:

0. Check the usage limit tracker and the load tracker, start the missing one (`LOAD_TAG=i8`); a failure is an
   incident and the owner is told. Propose to the owner the directory of the decision logs and wait for the answer.
   Create the branch `records/i8`, the findings file, the push log and the incident log.
1. Add the rows of `CATALOG.md` for every new id of `acceptance.md` and set the version pin of the contract set in
   the acceptance code to 1.5.0 (CR-T-I7-00-1).
2. Read the task files, the changed contracts and the code they concern. Note facts that differ from this package.
3. Propose the name of the directory of the work secrets (D-101 item 7) and tell the owner where the two files of
   the bot go ("Messages to the owner").
4. Plan each work item (`plans/lead-i8.md`), the order, the write sets, one brief per worker and verifying agent.
   For every acceptance check list the stubs and the old checks it depends on.
5. Check the plan (every requirement maps to a brief; parallel write sets do not overlap; every heavy job has a
   log path) and start a new session from the state file.

## Constraints on the order of work

| # | Constraint | Why |
| --- | --- | --- |
| 1 | T-I8-00 first, by the lead alone | Everything below is decided there |
| 2 | T-I8-01 (tool descriptions) is the first task after it; later tasks that add or change a tool update the list themselves | D-096 |
| 3 | T-I8-02 (secrets) is merged before T-I8-03 and before the acceptance of any service; no other task runs a stack while the secrets are being moved | Every stack reads the secrets |
| 4 | T-I8-03 (messages) comes early; once accepted, the lead uses it in this iteration | Owner |
| 5 | **`contracts/**` and `deploy/**` are global settings.** The contracts change only through this package; `deploy/` changes only as far as "Secrets" needs | D-083, D-084 |
| 6 | Memory and CPU limits of the containers do not change | D-003, D-083 |
| 7 | Image builds and other heavy runs go one at a time | D-082 |
| 8 | Acceptance tests are written by agents that did not write the code they check | D-053 |

## Tool descriptions (TD-18, D-096)

1. Every tool (the tools of `tools/`, the targets of `make`) has a description of the form of its result: output,
   exit codes, file, log entry, change of state; a file is not assumed. The description says whether it may run in
   the background.
2. One common list of all tools: for each, what it does, when it must be used, how (command and main parameters),
   in what form it gives its result, and a link to the details. Internal targets of `make` are marked as internal.
3. The list is compared with `make help` and with the directory `tools/`: nothing is missing.
4. Each description is checked by running the tool. Tools that change or delete state are checked in their safe
   mode or in a project of their own; where there is none, the description says that it was checked by reading.
5. The description of the dev stack states: parallel test stacks are not independent; `dist` of `gateway` and `web`
   in a fresh working copy is built beforehand; what `make clean` removes; how to set the dev password without a
   terminal.
6. The place and the form of the list are the lead's choice; `AGENTS.md` points to `tools/README.md` until then, so
   that file names the list if it is elsewhere.

## Secrets (BL-5, D-101)

Facts on `main`: the working stack reads `deploy/secrets/`; the dev stack reads `~/.claude/ta-dev/secrets`, and its
guard refuses a secrets directory inside the repository; test stacks generate throwaway secrets under `/tmp`;
the password of the dev account was put outside the repository by the lead of iteration 7
(`~/.claude/ta-dev/app_password.txt`); the targets `boundaries` and the acceptance tools mount the whole working
copy into containers.

1. `secrets/` in the root of the project holds every password, token and key used in the work. It is ignored by
   git.
2. `secrets/deploy/<environment>/` (`prod`, `dev`; new ones as they appear) holds the secrets of an environment in
   the same split as `deploy/secrets/` has now. Beside `deploy` is one directory for the secrets of the work on
   the project; its name is proposed by the lead.
3. Everything that is not a secret stays where it is; the templates `*.example` stay in `deploy/secrets/`.
4. The existing real secret files are moved by the one who changes their place, **by a copy command**. No content
   is printed or logged. The old files stay until the owner allows to delete them.
5. The throwaway secrets of a test stack are in `secrets/deploy/test/<project of the stack>/` and are removed
   with the stack, as today. In CI the path is the same, inside the working copy of the run.
6. Constraints that matter:
   - no image build context and no container gets `secrets/` or a part of it except the files the service reads
     (containers that mount the working copy must not see it);
   - dev and test commands never read or change `secrets/deploy/prod/`; the dev guard accepts only the dev
     directory, a test stack only its own directory under `secrets/deploy/test/`;
   - every working copy of an agent reaches the same secrets (git does not carry an ignored directory into a new
     working copy), without copies of the secret files per working copy;
   - the permissions of the directories and files are not weaker than now.
7. The report of the task gives the final structure of `secrets/` (names only): the documentation records it.

## Messages to the owner (BL-1, D-102)

1. A new tool in `tools/`, called by a `make` target; the lead proposes their names and the report gives them.
2. It takes the label (`Решение`, `Прерывание`, `Пауза`) and the text and sends one message by the Bot API of
   Telegram. It reads the bot token and the chat id from two files in the directory of the work secrets.
3. All requirements to tools apply: a description of result, output, exit codes and background use; an entry in
   the common list, a line of `make help`, a README; `make lint-tools`, `make test-tools`, the image of the tools;
   no acceptance set (the element "other tools" of `/docs/design-i5.md`).
4. The token is never in code, output, logs, commit messages, command line arguments or the environment of a
   container. The tests use no real network.
5. A failed send ends with a non-zero exit code and a message that names the cause without the token; no retry
   loop.
6. When to send is a rule of `AGENTS.md`, "Telling the owner"; the tool does not decide it.
7. The owner creates the bot and puts the two files in place (a gate). Whether `api.telegram.org` is reachable from
   the host and from the container has not been checked: the lead checks it in T-I8-00 and tells the owner if not.

## TD-16

`make dev-up` for a service of a running dev stack restarts it: the check before the start does not add the limits
of the already running services of the same selection to the request (today it exits with code 3). The registry of
users and its refusals stay as they are.

## market-data

1. **TD-12.** `TestMarketDataHistoryStreamRulesAndRestart` fails on `main` with assertions about M3
   (`no M1 candle to aggregate`, `open_time` not equal to the previous plus 0 min). Find the cause. If the code
   contradicts the contracts, fix the code; if the test does, fix the test and state why; the test is not weakened
   (hard rule 3). The findings say which it was.
2. **TD-15.** Every REST request writes a line at level info, as `AGENTS.md`, "Logging", says.

## strategy-execution

1. **TD-17.** For each timeframe the number of late versions, missed versions and recoveries can be read: as
   metrics in `/metrics` and as log lines. What the module does with them does not change.
2. **Marker fields.** The event details carry `marker_position`, `marker_group`, `marker_symbol`, `marker_text`,
   `marker_color` of contract set 1.5.0; they are validated as the schema says, sent only when set, and an
   `update` may carry only the changed ones. No strategy sets them in this iteration.

## web

By `contracts/ws-protocol.md`, "Marker presentation" and "Marker actions". Facts on `main`: the appearance of a
marker follows the event type (`MarkerAppearance`: `MARKER` is a circle above the candle), the label is the text
with the timeframe (`PlacedMarker.label`), an `update` replaces text and details of the placed event
(`StrategyEvent.placedAs`), the tooltip is per candle.

1. A `MARKER` is drawn by the five fields; `BUY`, `SELL`, `MESSAGE` as before.
2. An `update` keeps the presentation fields it does not carry.
3. Grouping, the order in a group and regrouping after an `update` or a `hide`.
4. The visibility rule by chart timeframe stays as in the code; it is now in the contract.
5. **Acceptance of `web` (CR-T-I7-06-2).** Its checks compare the chart markers with the stored events that the
   visibility rule shows on the chart timeframe, and with the labels of 1.5.0; a new check covers the visibility
   rule. 14 checks fail on `main` today: AC-I2-10, AC-I2-21, AC-I2-06, AC-I2-07, AC-I1-05, AC-I2-08, AC-I2-20,
   NC-I2-04, AC-I3-09, AC-I3-11, AC-I3-13, AC-I4-12, AC-I7-13, NC-I7-01. Changing them is a part of the task: the
   brief names these protected paths in its write set.

## Which checks run when (this iteration)

| Moment | What runs | Who |
| --- | --- | --- |
| A worker changes the code of a service | `make lint-<service>`, `make test-<service>`, `make boundaries-<service>` | worker; verifying agent |
| Work on a service is finished | The dev acceptance of that service, for `market-data`, `strategy-execution`, `gateway`, `web` | lead (by a verifying agent) |
| A worker changes a tool or the acceptance code | `make lint-tools`, `make test-tools`; for acceptance code `make acceptance-selftest` | worker; verifying agent |
| `deploy/` changed (T-I8-02) | the checks of every unit, `make compose-check` | lead |
| Integration | The dev acceptance of the four services, one at a time; one start of the whole dev stack with the new secrets | lead |
| Iteration gate | No system set, no `make acceptance-all`, no prod acceptance, no dev acceptance of `strategy-management` or `strategy-outcomes` | lead |

The intermittent failure of AC-I3-09 (TD-2) is not a failure of this iteration if the same test fails the same way
on `main`; each occurrence goes to the findings and the run is repeated once.

## Resources

No container is added; limits and the memory budget do not change. The whole dev stack runs alone on the host. The
report gives the load of the heavy jobs.

## Decisions of the implementation level

The lead changes them without the owner if they do not touch an owner's decision; the report lists what changed.

| Topic | Decision |
| --- | --- |
| Contract version | 1.5.0; the topic name stays |
| Drawing of a marker | The label itself is the marker, no shape of the chart library under it |
| Fields on other types | Defined for `MARKER` only; other types ignore them |
| `marker_group` | Segments of `A-Za-z0-9_-` joined by dots, at most 128 characters |
| Timeframe of a marker | In the tooltip, as part of the text line |
