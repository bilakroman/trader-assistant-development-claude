# Iteration 1 summary

Package: `packages/i1/` 1.0.0 of the documentation repository (commit `4d02610`).
Collection branch: `integration/i1` (task PRs #1-#7 merged into it, T-I1-08 in PR #8). `main` holds only the
package (`03a1caa`) until the owner confirms the merge.

## Tasks

| Task | Title | Worker | Status | PR |
| --- | --- | --- | --- | --- |
| T-I1-01 | Repository skeleton and Kafka | Sonnet | accepted (report says PARTIAL only because `make` was missing on the host; later verified with real `make`) | #1 |
| T-I1-02 | market-data | Sonnet | accepted | #3 |
| T-I1-03 | strategy-execution | Sonnet | accepted | #2 |
| T-I1-04 | gateway | Sonnet | accepted | #4 |
| T-I1-05 | web | Sonnet | accepted | #5 |
| T-I1-06 | Integration of the full stack | Sonnet | accepted | #6 |
| T-I1-07 | Acceptance tests | Sonnet (fresh agent, did not implement T-I1-02..05) | accepted | #7 |
| T-I1-08 | Defect fixes, hardening, report | lead (complexity `design`) | this report | #8 |

Every task was accepted only after the lead re-ran its verification commands. No task failed verification twice, so
no task was reassigned to a more capable model. The lead itself ran on Claude Fable 5.2 until its weekly limit was
used up, then on Claude Opus 5.5 (owner decision of 2026-11-15).

## Final verification

From a clean state on the target laptop (2-3 cores, about 4 GiB for containers), branch `task/T-I1-08`
(``dd1e494`; the reports were added on top of it`), run by the lead with a watchdog for stalls and host sleep (neither occurred):

| Command | Result |
| --- | --- |
| `make clean` | exit 0 (1 s) |
| `make up` | exit 0 in 111 s (images rebuilt where sources changed; all containers healthy, kafka-init exit 0) |
| `make lint` | exit 0 in 440 s (formatters, linters, static analysers of every unit, boundary check: 0 violations) |
| `make test` | exit 0 in 96 s: market-data 4 Go packages ok, strategy-execution 58 passed, gateway 71 passed, web 63 passed, tools 13 + 10 passed |
| `make contracts` | exit 0 in 15 s (schemas and examples valid) |
| `make acceptance` | exit 0 in 1220 s: 16 of 16 checks PASS |

## Acceptance checks

Results of the final `make acceptance` run (durations are of the checks, stack operations are extra), and of the
three consecutive runs that accepted T-I1-07:

| Check | Final run | T-I1-07 series (runs 1-3) |
| --- | --- | --- |
| AC-I1-01 make up from a clean state | PASS 86.3 s | PASS, PASS, PASS (60.5 / 80.7 / 100.5 s) |
| AC-I1-02 open the page | PASS 5.2 s | PASS, PASS, PASS (2.4 / 5.0 / 6.0 s) |
| AC-I1-03 watch the page for 6 x T | PASS 16.4 s | PASS, PASS, PASS (14.6 / 15.8 / 18.9 s) |
| AC-I1-04 strategy events, 22 x T | PASS 51.2 s | PASS, PASS, PASS (47.3 / 50.4 / 53.2 s) |
| AC-I1-05 reload after two markers | PASS 29.3 s | PASS, PASS, PASS (25.4 / 32.2 / 26.3 s) |
| AC-I1-06 make down && make up, same candles | PASS 101.7 s | PASS, PASS, PASS (102.9 / 101.6 / 114.5 s) |
| AC-I1-07 every payload validates against /contracts | PASS 14.4 s | PASS, PASS, PASS (13.7 / 14.4 / 19.4 s) |
| AC-I1-08 ports, UIDs, secrets, Docker socket | PASS 6.4 s | PASS, PASS, PASS (3.0 / 5.3 / 8.7 s) |
| AC-I1-09 limits and memory after 5 minutes | PASS 41.4 s | PASS, PASS, PASS (39.7 / 40.7 / 41.3 s) |
| AC-I1-10 make lint | PASS 440.7 s | PASS, PASS, PASS (203.9 / 409.3 / 590.4 s) |
| AC-I1-11 restart with other generator settings | PASS 114.4 s | PASS, PASS, PASS (129.9 / 115.0 / 128.9 s) |
| NC-I1-01 candles without instrument | PASS 0.3 s | PASS, PASS, PASS (0.3 / 0.1 / 0.3 s) |
| NC-I1-02 market-data stopped | PASS 1.1 s | PASS, PASS, PASS (0.6 / 0.9 / 1.7 s) |
| NC-I1-03 malformed candle message | PASS 0.6 s | PASS, PASS, PASS (0.6 / 0.6 / 0.8 s) |
| NC-I1-04 invalid WebSocket frame | PASS 0.1 s | PASS, PASS, PASS (0.0 / 0.0 / 0.1 s) |
| NC-I1-05 run process killed | PASS 36.7 s | PASS, PASS, PASS (35.6 / 34.8 / 33.2 s) |
| total | PASS 946.2 s | PASS 680.4 s / 906.7 s / 1144.2 s |

AC-I1-12 (the owner looks at the page at `http://127.0.0.1:8080`) is manual: PASS, confirmed by the owner on 2026-11-15 (chart present, candles appear and update, markers show the candle number, status label in the top right corner of the chart, synthetic data label).

## Resources

See `reports/i1-resources.md` (`make measure` after more than 5 minutes of running, taken by AC-I1-09 of the final
run). Summary: the whole stack uses about 524 MiB on average (577 MiB peak) of 1808 MiB of limits; kafka is the largest (413 MiB average, 459 MiB peak of 640 MiB); every container stays within its memory limit.

## Hardening review (T-I1-08)

| Rule | Result |
| --- | --- |
| Layer boundaries | `make boundaries` (part of `make lint`): 0 violations |
| Pinned versions, lock files | every base image on an exact tag; Go `go.sum` (and `go mod tidy -diff` clean), npm `package-lock.json` with exact versions in `package.json`, Python requirements compiled with hashes (pip-compile) |
| Non-root containers | market-data, strategy-execution, gateway uid 10001; web uid 101; kafka uid 1000 (image default); acceptance container runs as the calling user |
| No secrets | gitleaks 8.30.0 over the working tree (in AC-I1-08, with a planted canary) and over the whole git history (`gitleaks git --log-opts=--all`, 25 commits): no leaks |
| No Docker socket | no compose service and no script mounts or calls it from a container; AC-I1-08 checks every container |
| Unused dependencies | none found: every declared package is imported, is a peer dependency of NestJS (`rxjs`, `@nestjs/platform-express`) or is a tool run by lint/test/build |
| Commented-out code | none (the only match is a deliberate fixture of the boundary checker's own tests) |
| JSON log lines | market-data, strategy-execution, gateway, web log JSON lines with `timestamp`, `level`, `service`, `message` and `correlation_id` where a request has one. Kafka and kafka-init are third-party images and log plain text (known limitation) |

Defects found and fixed in T-I1-08: `web` logged both health probes at info every 5 s, burying significant events;
the probe locations no longer log (same fix as T-I1-06 made in market-data). T-I1-07 reported no defects in the
implementation.

## Dependency vulnerability scan

| Lock file | Tool | High / critical | Other |
| --- | --- | --- | --- |
| `services/market-data/go.sum` | govulncheck 1.1.4 | 0 | none |
| `services/strategy-execution/requirements.txt`, `requirements-dev.txt` | pip-audit 2.9.0 | 0 | none |
| `tools/contracts/requirements.txt`, `tools/requirements-dev.txt` | pip-audit 2.9.0 | 0 | none |
| `tests/acceptance/requirements.txt` | pip-audit 2.9.0 | 0 | none |
| `services/gateway/package-lock.json` | npm audit | 0 | 4 low, 22 moderate, all in development tools only (jest, typescript-eslint through `glob`, `minimatch`, `deepmerge`); production dependencies: 0 |
| `services/web/package-lock.json` | npm audit | 0 | 7 moderate, all in development tools only (typescript-eslint through `minimatch`); production dependencies: 0 |

The moderate and low findings are left as they are: they affect only tools that run on the developer's machine
against the project's own files, and fixing them needs major-version changes of jest and typescript-eslint.

## Substitutions and deviations

Collected from the task reports and from the lead's work.

Libraries and versions
- gateway: NestJS 11.2.10 instead of the newest 12.x (12 is ESM-only; the toolchain is CommonJS with ts-jest).
- gateway: plain `ws` 8.23.0 attached to Nest's HTTP server instead of `@nestjs/platform-ws` (the Nest message
  model does not fit `ws-protocol.md`; the handshake needs the access policy and a real HTTP 403/404).
- strategy-execution and gateway validate incoming Kafka messages with hand-written validators, not a JSON Schema
  library at runtime (the runtime images do not carry `/contracts`); unit tests compare them with the schemas.
- web: CSP `style-src 'self'` plus one sha256 hash for the inline style of lightweight-charts 5.3.0 (must be
  recomputed when the library is upgraded); `STOPSIGNAL SIGTERM` because the image default SIGQUIT took 10.6 s.
- Acceptance: Playwright Python image `v1.60.0-noble`; Chromium runs with `--no-sandbox` (capabilities dropped).

Behaviour and contracts
- Unconfigured instrument/timeframe of a valid format: 200 with empty `items` (owner decision, CR-T-I1-02-1).
- market-data replaces a non-UUID `X-Correlation-Id` with a generated one (the contract types it as uuid).
- A refused access (never happens with `AllowAll`) is answered 403 with code `INTERNAL_ERROR` (CR-T-I1-08-1).
- gateway: unsubscribe of an unknown subscription is answered `UNKNOWN_SUBSCRIPTION`; subscribing twice is
  idempotent; candle messages are passed through without deduplication (the web applies the merge rules).
- market-data: live version k of an interval is emitted at k/N of the interval; publish failures are logged and
  the feed continues.

Operations and build
- `make measure` samples on the host with `docker stats` and `docker inspect`; the formatting tool runs in a
  container without the Docker socket. `make acceptance` likewise performs stack operations on the host
  (`tests/acceptance/run.sh`) and asserts in a container without the Docker socket; AC-I1-04 asks the host for a
  restart through a request/done file handshake.
- `make up` treats `*-init` containers as one-shot (must exit 0).
- `make integration` on the full stack stops market-data and restarts strategy-execution around the tests (the
  integration test needs a silent candle topic and a fresh run).
- Health probes are logged at debug in market-data and not logged in web.
- Compose uses `mem_limit`/`cpus` instead of `deploy.resources`; Kafka data lives in the named volume `kafka-data`
  (removed by `make clean`); the kafka root file system is not read-only (the broker writes under `/opt/kafka`).
- market-data listens on a fixed `:8080` (no new variable).
- `acceptance` compose service under profile `acceptance` (not started by `make up`), a tool container without
  health endpoints; the `acceptance` target also lints the test code; it leaves the default stack running.
- Empty `.gitkeep` files from T-I1-01 where directories had no files yet.
- Test layout: unit tests of web and gateway live under `test/unit/model` and `test/unit/usecases`, because the
  boundary checker treats any directory named `domain` or `application` as a layer.
- gateway ESLint: `@typescript-eslint/no-extraneous-class` with `allowWithDecorator: true` (NestJS modules).

Lead's own corrections and mistakes
- `1a9c1d6`: `RUN_DEV` in the Makefile mounts `contracts/` read-only into dev containers (missing in T-I1-01).
- While merging, the lead twice broke `deploy/compose.yaml` on `integration/i1`: a duplicated `gateway` entry
  (fixed in `151fd2c`) and a lost `networks: [backend]` of `gateway` (fixed in `f40c647`). Since then every merge
  touching compose is followed by a check of networks, limits, ports and dependencies of the resolved config.
- PRs #3 and #5 had no CI run (merge conflicts at the time); PR #6 was merged while CI was still running (it passed
  afterwards).
- T-I1-07: the worker was lost when the laptop had to be rebooted (power problem, the host had slept for about 2.5
  hours); the lead wrote its report from the worker's hand-over and ran runs 2 and 3. Run 1 (worker) is counted by
  owner decision; its log was lost, its table is in the lead's transcript.

## Change requests

| Id | Subject | State |
| --- | --- | --- |
| CR-T-I1-02-1 | Unconfigured instrument/timeframe in `GET /api/v1/candles` | owner decided (iteration 1: 200 empty; iteration 2: 404); documentation change open |
| CR-T-I1-08-1 | No error code for a refused request (`error.schema.json`) | open, matters from iteration 2 |

## Known limitations

- Kafka and kafka-init log plain text, not JSON lines (third-party image).
- The secret scan inside `make acceptance` covers the working tree; the history scan was run once by the lead.
- `make acceptance` takes 15-25 minutes on the target laptop; most of the spread is `make lint` (AC-I1-10: 204 s,
  409 s, 590 s in the three runs of T-I1-07), which competes for the two or three cores with the running stack.
- `make up` from a cold state (no images) takes several minutes because all images are built; with built images it
  is about 1-2 minutes.
- Moderate and low vulnerability findings remain in development tools of gateway and web (see above).

## Command-Query Separation: would it have helped?

The lead's assessment on the real code of iteration 1: no, it would not have prevented any defect, and applying it
strictly would have made two central classes worse.

- `ClosedCandleGate.admit(candle) -> bool` (strategy-execution) remembers the sequence and answers whether the
  candle is admitted. This "check and record" is one atomic decision: split into `is_new(candle)` and
  `remember(candle)`, every caller must call both in the right order, and forgetting the second call silently
  duplicates markers. The combined method is the safer design.
- `Strategy.on_candle(candle) -> list[EventDraft]` (`EveryFifthCandle`) advances the counter and returns the events
  it produced. CQS would need a separate query for the produced events, i.e. state that holds "events of the last
  candle" between two calls: more state, same behaviour.
- Most other code already separates naturally: history is read through queries (`GET /api/v1/candles`, the
  in-memory store) and changes flow through commands (Kafka publish, `Append` without a return value).

Where CQS could help later: application services with several callers (iteration 2 with storage and more
strategies), where a query with a hidden side effect is a real risk. A light rule - "queries have no observable side
effects; commands may return what they created" - would fit this codebase; strict CQS would not. Recommendation:
keep it out of the hard rules, review again when iteration 2 introduces persistence.
