# Acceptance, iteration 8

Goes to `/docs/acceptance-i8.md` of the development repository, next to `/docs/acceptance.md`,
`/docs/acceptance-i3.md` .. `/docs/acceptance-i7.md`, which stay. Protected.

Iteration 8 is accepted when every automated check below passes, the owner has received the test message
(AC-I8-11) and accepts the iteration by its report.

**Dev acceptance of the affected services only** (owner): `make acceptance-dev SERVICE=<service>` for
`market-data`, `strategy-execution`, `gateway`, `web`, and one start of the whole dev stack with the new place of
the secrets. No system set, no `make acceptance-all`, no prod acceptance, no sets of `strategy-management` and
`strategy-outcomes`.

The command names are suggestions; the report lists the real ones. **Every id below is new and needs a row in
`tests/acceptance/CATALOG.md`**, added in T-I8-00.

## Checks

| ID | Where | What is checked | How to check | Pass condition |
| --- | --- | --- | --- | --- |
| AC-I8-01 | T-I8-00 | Contracts 1.5.0 and the version pin | `make contracts`; `make acceptance-selftest` on the first commit | Both exit 0 |
| AC-I8-02 | T-I8-01 | The common list of tools is complete | Compare the list with `make help` and `ls tools/` by a script or a table in the report | Every tool and target is in the list with what, when, how, result form, link; internal targets are marked |
| AC-I8-03 | T-I8-01 | The descriptions are true | The verifying agent runs the tools as described (safe mode for those that change state) | Output, exit codes and files are as described; what was checked by reading is named |
| AC-I8-04 | T-I8-02 | The layout of `secrets/` | `git check-ignore` on a file in each directory; `git status`; listing of names | The layout of `design-i8.md`; nothing of `secrets/` is tracked; templates stay in `deploy/secrets/` |
| AC-I8-05 | T-I8-02 | The secrets are copied intact | Compare checksums of the old and new files; print only names and equal or not | Every old file has an equal new one; the old files are still there; no content in any output or log |
| AC-I8-06 | T-I8-02 | Every stack reads the new place | `make check-secrets` for prod; `make dev-up` of all services from a fresh working copy of an agent; the test stack of one integration target, then its removal | Exit 0, every service ready; the dev stack reads `secrets/deploy/dev`; no secret file was copied into the working copy; the test secrets are under `secrets/deploy/test/` and are gone with the stack |
| AC-I8-07 | T-I8-03 | The message tool | `make test-tools` (a fake API); the target with a wrong token file | A message of each label is sent as label and text; a failure exits non-zero and names the cause; the token is in no output |
| AC-I8-08 | T-I8-03 | The description of the tool | The common list, `make help`, the README | All there, with result, exit codes, background use |
| AC-I8-09 | T-I8-04 | TD-16 | With the dev stack up, `make dev-up` for one of its services | Exit 0; that service is restarted (`State.StartedAt` changed), the others are not; a service held by another agent is still refused |
| AC-I8-10 | T-I8-05 | TD-12 | `make integration-market-data` against a test stack | The test passes; the findings name the cause and what was changed |
| AC-I8-11 | T-I8-03 | **Real message** (kind `manual`) | The owner puts the two files in place; the lead sends a test message | The owner confirms that it arrived |
| AC-I8-12 | T-I8-05 | TD-15 | The dev acceptance of `market-data`: a REST request, then the log | One info line for the request with its correlation id |
| AC-I8-13 | T-I8-06 | TD-17 | Unit tests over late, missed and recovered versions; `/metrics` and the log in the dev acceptance | The counts by timeframe equal the cases of the test; the metrics are present |
| AC-I8-14 | T-I8-06 | Marker fields in events | Unit tests of the encoder; the schema of 1.5.0 | Events with each field validate; absent fields are not sent; an `update` carries only the set ones, an empty string among them; invalid values are refused |
| AC-I8-15 | T-I8-07 | Position, label, colour | The dev acceptance of `web` with marker events of the stubs | `above`, `below`, `center` are drawn there; label = symbol, else short name, else `●`; colour as given; the tooltip has `content.text` |
| AC-I8-16 | T-I8-07 | Groups | The same | Same candle, position and code: one marker with the label and colour of the earliest created, all texts in the tooltip on separate lines; different code, parent code, position or no code: separate |
| AC-I8-17 | T-I8-07 | `update` and regrouping | The same, live and after a reload | A partial `update` keeps the other fields; an empty string replaces the value and is drawn as absent; a change of group or position and a `hide` redraw both groups; the order stays by creation; the reload gives the same picture |
| AC-I8-18 | T-I8-07 | Visibility by chart timeframe | The same, on M1, M3, M5, M15, H1 | H1 everywhere, M5 only on M5, M3 only on M3, no timeframe everywhere |
| AC-I8-19 | T-I8-07 | The old checks of `web` follow the rules | The dev acceptance of `web` | The set passes, the 14 checks of `design-i8.md` among them |
| AC-I8-20 | T-I8-08 | Dev acceptance of the affected services | On the integrated code, one at a time | Each PASS |
| AC-I8-21 | T-I8-08 | No strategy changed | `git diff origin/main` of the code of the strategies and of the market structure module | Only the framework parts of TD-17 and of the marker fields changed; the report lists the files |

## Negative checks

| ID | Where | What is checked | How to check | Pass condition |
| --- | --- | --- | --- | --- |
| NC-I8-01 | T-I8-02 | Dev never uses prod secrets | A dev target with the prod directory, a test directory, a directory outside `secrets/`; a test stack with the prod or dev directory | Each refused, non-zero exit, nothing changed |
| NC-I8-02 | T-I8-02 | `secrets/` does not leak | List the files seen by the containers that mount the working copy; the build contexts of the images | No file of `secrets/` is visible |
| NC-I8-03 | T-I8-03 | The token does not leak | Tool tests and a run with a fake token: output, logs, process arguments, container environment | The token appears nowhere |
| NC-I8-04 | T-I8-07 | Fields on other types | A `BUY` and a `MESSAGE` with the marker fields | Drawn as before |

## Iteration report

`reports/i8-summary.md`, `-resources.md`, `-findings.md`, `-pushes.md`, as in iteration 7, and by D-095 the
directory of the decision logs, the collected logs and the incident log; the message that reports the iteration
complete names the directory. The summary also gives: the final structure of `secrets/` (names only) and the name
chosen for the directory of work secrets; the names of the message tool and its target; the cause of TD-12; every
CI failure and manual re-run; every occurrence of AC-I3-09; the cases where a real run found what the self-tests
missed; open items and change requests.
