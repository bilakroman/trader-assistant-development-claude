# Iteration 2 build: state

## ITERATION 2 DONE 2026-11-18 (latest)

- PR #27 `integration/i2` -> `main` merged (`5860ea0`, CI green), on the owner's acceptance of AC-I2-18.
- Open for later iterations: shared Compose volumes bug (test stacks vs operator stack), axis time-zone check with
  real-time data, open CRs (01-1, 02-1, 04-1, 05-1, 07-1, 11-1), CPU budget on the target laptop.

## Iteration 2 complete except AC-I2-18 and the merge to main 2026-11-18 18:05 UTC

- Final clean-state verification (owner go-ahead, acceptance selective) on `task/T-I2-11` `98e34b6`: make clean,
  secrets, up (125 s), lint (stack stopped, 0 boundary violations), test, contracts, audit, acceptance selective
  (AC-I2-01, 06, 10, 19): all exit 0; load 0.7-3.6. Recorded in `reports/i2-summary.md`.
- T-I2-11 final PR #25 merged (CI green). `integration/i2` holds iteration 2 complete.
- AC-I2-18 accepted by the owner (2026-11-18); time-zone check of the axis deferred to real-time data. Owner: accepted;
  merging `integration/i2` into `main` via PR.

## Waiting for the owner's go-ahead 2026-11-18 17:20 UTC

- T-I2-11 lead checks done: `make lint` (stack stopped) exit 0, boundaries 6 services 0 violations (AC-I2-16);
  `make audit` exit 0; Loki secret search after activity (wrong/correct login, candles, run start/stop, logout):
  none of 18 secret files, the signing key, the owner's password or the cookie id in 1377 lines.
- `task/T-I2-11` = `98e34b6` (pushed; earlier parts merged as PR #20, #22, #23): `reports/i2-resources.md`,
  `reports/i2-summary.md` (final verification marked pending), `change-requests/CR-T-I2-11-1.md` (Kafka ANONYMOUS
  super user on loopback listeners, documented exception recommended).
- WAITING: owner's go-ahead for the final clean-state run (`make clean`, `make secrets`, `make up`, `make lint`,
  `make test`, `make contracts`, `make audit`, `make acceptance`; acceptance full or selective per owner). Then fill
  the summary, open the T-I2-11 PR, owner AC-I2-18, merge `integration/i2` to `main` on the owner's word.

## Checkpoint 2026-11-18 16:55 UTC

- SELECTIVE ACCEPTANCE RUN (lead, owner decision): T-I2-10 suite at `e02b464` (integration `3215e28`, incl. PR #23),
  clean start: AC-I2-01 passed, AC-I2-06 passed (64 s), AC-I2-10 passed (74 s), AC-I2-19 passed (114 s);
  preparation ops ok (secrets-canary exit 1 is the expected detection of the planted secret). Stack down after.
- T-I2-10 ACCEPTED, PR #24 merged (`d71a729`), CI green, compose-check ok. Full runs A and C 31/31 on `1adfd4a`;
  B and D failures were harness races, fixed and covered by the selective run. Mutation experiments: AC-I2-02 (outcomes
  guard removed), AC-I2-07 (old markers kept). Outside tests/acceptance only the Makefile help text.
- Next: T-I2-11 (lead): make lint (AC-I2-16) and the locked hardening checks, i2-resources and i2-summary reports,
  final PR. STOP before the final clean-state run and wait for the owner.

## Waiting for the owner 2026-11-18 16:30 UTC

- T-I2-10 PARTIAL, PR #24 open (`e02b464`), stack down, worker waiting. Counted runs: A 31/31 (2820 s, integration
  `1adfd4a`), B 30/31 (AC-I2-10 harness bound, load), C 31/31 (3315 s, `1adfd4a`), D 28/31 after PR #23 (`3215e28`):
  AC-I2-06, -10, -19 harness races under load 20-44; fixes committed, not run. Not achieved: three consecutive green
  runs on the final configuration. Mutation experiments done (AC-I2-02 via the outcomes guard, AC-I2-07 via
  EventLog/markers). Load mean/max: A 6.9/13.4, B 10.5/16.9, C 10.4/19.8, D 20.8/44.2 (cause of D not isolated;
  lead's per-process sample during D: desktop app ~1.3-1.5 cores, dockerd/containerd ~0.9, Kafka ~0.6, pytest ~0.5;
  idle stack after #23 2.8).
- OWNER INSTRUCTION 2026-11-18 ~17:00 UTC: before the T-I2-11 final clean-state run (`make clean` ... `make acceptance`)
  STOP and wait for the owner's explicit confirmation.
- OWNER DECISION 2026-11-18 ~16:50 UTC: given the green full runs A and C, only a selective run is needed: clean start
  with AC-I2-01 (PR #23 health checks) plus AC-I2-06, AC-I2-10, AC-I2-19 (harness changed after run D). If they pass,
  T-I2-10 acceptance is considered complete (instead of three more consecutive full runs). Lead runs it with
  `scratchpad/acceptance-subset.sh` (run.sh preparation lines 1-301 verbatim, then those checks).
- Remaining after that: lead verification and merge of T-I2-10; T-I2-11 locked checks (Loki secret search, account
  least privilege, `make audit`), `reports/i2-resources.md`, `reports/i2-summary.md`, final PR, merge to main (owner).

## Resumed 2026-11-18 09:55 UTC

- After a reboot and the limit reset (5-hour 14 %, weekly 60 %). Docs package 1.1.2 (D-051, D-052) copied to
  `integration/i2` (`a695606`).
- T-I2-11 part 1 merged (PR #20, lead): Kafka health check `nc -z localhost 9092` (was a JVM every 15 s), tool
  containers `--cpus $(DEV_CPUS)` (2), market-data `go build -p 2`. Verified: `make up` 153 s all healthy, Kafka idle
  CPU 6.7 % (was 46-125 % in acceptance), compose-check ok (also after the merge). CI green.
- T-I2-11 part 2 merged (PR #21, Sonnet worker): NC-I2-07 fix, strategy-execution `ResilientAmqpSession` reconnects
  (backoff 1-15 s), statuses buffered (1000, oldest dropped with a warning) and sent in order after reconnect,
  `executor.started` only at process start, readiness false while disconnected; new `make outage-strategy-execution`
  (host stops RabbitMQ 5 s between two test phases). Lead verified: lint ok, unit 172, `make up`, integration 6 passed
  (2 outage phases skipped there), outage target both phases passed, one `executor started` line (no restart),
  compose-check ok (also after the merge). CI green. Not checked by the worker: strategy-management-worker reconnect
  (covered end to end by NC-I2-07 in acceptance); outage test not seen failing on the old code.
- Next: T-I2-10 counted runs (worker ae7b93c4b3a4b718e, merge integration first).
- T-I2-11 parts 3 and 4 merged (lead): PR #22 RabbitMQ health check `nc -z localhost 5672` (rabbitmq-diagnostics
  booted an Erlang VM every 10 s, ~40 % of a core); PR #23 all 17 health checks `interval: 30s`, `start_interval: 2s`
  (health-check process spawning drove system CPU to 48 % and load ~10 during acceptance). PR #23 CI failed once on
  `install-php-extensions` in the strategy-outcomes dev image (CI network, unrelated), green on re-run. Verified: up
  136 s / 168 s, all healthy, compose-check ok (also after merges); idle full stack load falling to 2.8, sys CPU 25 %.
- OWNER INSTRUCTION 2026-11-18 ~16:10 UTC: the acceptance run in progress may finish, but NO new `make acceptance`
  run starts until the owner agrees; acceptance runs are discussed separately afterwards. Worker told.
- LOAD ANALYSIS (lead, 2026-11-18 15:50 UTC, acceptance running after PR #23): load 23, CPU 26 % user / 62 % sys,
  CPU pressure some avg10 77 %, no memory pressure. Per-process kernel+user time over 5 s: Claude desktop app
  processes ~1.5 cores, containerd + dockerd ~0.9 cores, Kafka JVM ~0.6, Chromium (Playwright) ~0.4, Loki ~0.2,
  xfwm4 ~0.2. The host itself (a VM, desktop app, Docker daemon handling the suite's docker calls) is a large share;
  the stack's own containers ~1.4 GiB. For the summary: acceptance load on this VM is not representative of the
  target laptop; recommend measuring there and running acceptance without the desktop app in the foreground.
- T-I2-11 static hardening (lead, 2026-11-18 11:00 UTC): no migration file has more than one commit (none edited
  after merge); all 20 compose services (incl. profiles) run non-root with `no-new-privileges`; published ports only
  on 127.0.0.1 (3000, 5432, 6379, 8080, 8081 admin-tools, 9090, 9094, 12201 alloy GELF, 15672); read-only root
  everywhere except kafka, kafka-init, kafka-ui, rabbitmq (they write to their image paths; design allows "where the
  service allows it"). Still to do under the lock: search Loki for the test secrets, broker/database least privilege,
  `make audit`.

## PAUSED BY LIMIT 2026-11-18 06:58 UTC

- 5-hour limit 82 %; resets 09:20 UTC (10:20 local). Nothing running.
- `task/T-I2-10` = `632d047` (wip, pushed, no upstream: `git push origin HEAD:refs/heads/task/T-I2-10`). All AC-I2
  checks except 16 and 18, all NC-I2, AC-I1-02/03/06/07/11. Throwaway secrets/account via compose override; bridge in
  `run.sh` for stack operations; load sampler `facts/load.log`. CR-T-I2-10-1 (canvas axis labels), CR-T-I2-10-2
  (Kyiv/Kiev) written. Run 1 (~55 min, not counted): 20/31 passed incl. AC-I2-12 (D-050) and AC-I2-15; harness
  failures AC-I2-01/13/14/19, AC-I1-11 (-> AC-I2-17) fixed but not re-run.
- PRODUCT DEFECTS found by T-I2-10 (for T-I2-11, lead):
  (1) NC-I2-07: after RabbitMQ stop/start the strategy-execution process crashes, restarts and sends
      `executor.started`, so the run ends `stopped/executor_restarted` instead of staying `running` (or
      `failed/start_timeout`). Fix: reconnect the AMQP consumer/publisher instead of exiting.
  (2) AC-I2-21(d): Chromium reports `Europe/Kiev` for Kyiv -> CR-T-I2-10-2 (docs decision).
  (3) LOAD: 9-20 during acceptance; the Kafka container's own health check starts a JVM (`java -Xmx48m`) every
      interval. Fix in deploy (lighter check or longer interval) in T-I2-11.
- Left in T-I2-10: three counted runs (cannot all be green while NC-I2-07 and AC-I2-21(d) fail), two broken-build
  experiments (AC-I2-02 events guard, AC-I2-07 old markers), report, PR, load before/after.
- OWNER DECISIONS (docs branch `docs/i2-cr-10` `fc8bce9`, package 1.1.2, contracts unchanged; copy
  `docs/acceptance.md` verbatim once merged to docs main): D-051 (CR-T-I2-10-1) time-axis labels not checked
  automatically, AC-I2-21(d) checks only `time-zone`, labels checked manually by the owner in AC-I2-18; D-052
  (CR-T-I2-10-2) `time-zone` shows the browser's zone name as reported; the check accepts `Europe/Kyiv` or the IANA
  alias `Europe/Kiev`. Docs session agrees to fix NC-I2-07 and the Kafka health check in T-I2-11.
- Resume plan: fix defect (1) and load (3) first (T-I2-11 branch, lead/worker), merge, then T-I2-10 counted runs.

## Resumed 2026-11-18 04:22 UTC

- D-050 LOGGING FIX merged (PR #19, part of T-I2-11, Sonnet worker). Worker: lint+test all six services (management
  276, outcomes 185, execution 155, gateway 236, market-data, web), nginx -t ok. Lead stack check under the lock
  (make clean, up, login, candles, start run, first event, stop, logout): Loki info lines in the last 5 min for every
  application container (gateway, market-data, strategy-execution, strategy-management, -worker, strategy-outcomes,
  -worker, web) with `request served`, `run state changed`, `executor message received`, `outbox message delivered`,
  `strategy event stored`, `command received`, `run status sent`; compose-check ok (also after the merge). CI green.
  Deviations: market-data `duration_ms` (others `duration_seconds`); gateway does not log each consumed Kafka message
  (candles, run states) - lead reading: rule targets commands/statuses; web path_template `/api/`, `/ws`, `static`.
- Load finding for T-I2-11: `docker build` of market-data compiles Go with all cores (load 24 during build); add
  `-p 2` or similar to the Go build in its Dockerfile.

- ACCEPTANCE LOAD (for the iteration summary): the first T-I2-10 acceptance run held load 13-16 on 6 cores for > 10 min
  (Kafka JVM CLI per check, many `docker run`/`exec`, Kafka > 1 core). Owner (via docs session): a test defect, the suite
  must pass on 2-3 cores. Worker told: one long-lived client per broker, suite container `cpus` 1-1.5, checks
  sequential, before/after load in the T-I2-10 report.

- OWNER DECISION D-050 (resolves CR-T-I2-09-1; docs branch `docs/i2-cr-09-1` `e20ace2`, package 1.1.1, contracts
  unchanged): (1) AC-I2-12 suite itself loads the page, starts a run, waits for the first event, stops it, then
  checks Loki lines of every application container in the last 5 min; (2) new AGENTS.md logging rule: info line per
  served REST request (not health/metrics: method, route template, status, duration, correlation id), per run state
  change made or applied, per published/stored strategy event, per received command/status message; no heartbeats.
  When the docs main merges it (owner confirmation), copy protected `docs/acceptance.md` and `AGENTS.md` verbatim in a
  separate commit to `integration/i2`, citing the docs commit.
- T-I2-10 worker told to implement AC-I2-12 per D-050. Logging fix started as part of T-I2-11: worker on `task/T-I2-11-logging` from `4578bac` (no upstream). Two workers now (the old maximum).

- After a reboot and the limit reset (5-hour 12 %, weekly 48 %). Machine now 6 cores; owner keeps the old rules (one
  heavy job, same number of workers, load below 3). T-I2-10 worker (ae7b93c4b3a4b718e) resumed from `b846ac6`; AC-I2-12
  implemented as written and marked "awaiting decision on CR-T-I2-09-1" (no owner decision yet).

## PAUSED BY LIMIT 2026-11-17 18:50 UTC

- 5-hour limit 80 % and rising +9 per 10 min; paused early. Resets 20:50 UTC (21:50 local). Nothing running.
- `task/T-I2-10` = `b846ac6` (wip, pushed, NO upstream: push with `git push origin HEAD:refs/heads/task/T-I2-10`).
  Done: requirements (pika, pyyaml, hash-locked), `tests/acceptance/compose.acceptance.yaml` override (throwaway
  secrets in `tests/acceptance/.run/secrets`, acceptance container on frontend+observability, `acceptance-host` on the
  host network for 127.0.0.1 checks), `config.py`, `account.py`. Left: page objects, REST/WS/Kafka/RabbitMQ/Loki
  clients, all AC-I2/NC-I2 checks, `run.sh`, result table, three full runs, two broken-build experiments, report, PR.
  Planned CR-T-I2-10-1: chart axis labels are canvas-drawn, no DOM selector for AC-I2-21(d).
- Resume: SendMessage to agent ae7b93c4b3a4b718e (T-I2-10) if the session survived, otherwise a fresh Sonnet worker
  from the WIP branch. Then T-I2-11 (lead).

## Checkpoint 2026-11-17 18:35 UTC

- T-I2-09 ACCEPTED, PR #18 merged. Sonnet worker (PARTIAL: browser check left to the lead). Lead verification under
  the lock: `make clean && make secrets && make up` 152 s (< 300), 0 unhealthy; `make compose-check` ok (also after the
  merge); browser: login, M1/M5/M15 (303/301/300), start -> running, markers = stored events (2), stop, reload keeps
  stopped + markers; Grafana: every panel query returns data via /api/ds/query (logs panel needs its variables; Loki
  has lines); `make measure` with an active run ~13 min after up: no container above its limit, highest alloy
  106.7/128, kafka 426.5/640, gateway 92.6/192; `make integration` full stack: market-data, execution 6, outcomes,
  management ok, gateway failed once (live candle feed) -> LEAD FIX on `task/T-I2-09` (`e9dcab1`): malformed-message
  test waits for its own candle, delivery test accepts candle and event in either order (`nextAll`); then
  `make integration-gateway` 3 x 42/42 on the full stack. CI green.
- T-I2-09 changes: `make integration` stops/restarts the queue consumers around strategy-management tests;
  govulncheck image cached (`tools/govulncheck/Dockerfile`); `export COMPOSE_PARALLEL_LIMIT ?= 1`; dashboard 5xx panel
  zero series; README rewritten. Gateway error line after restart = the integration test's deliberate malformed
  message (expected).
- CR-T-I2-09-1 OPEN, sent to the docs session: the four PHP containers log nothing after start, so AC-I2-12 (lines of
  every application container in the last 5 minutes) fails on a quiet stack. Needs a documentation decision before
  or during T-I2-10; we do not weaken the check ourselves.
- Accepted: 01..09. Next: T-I2-10 (acceptance tests), then T-I2-11 (lead, design).

## Checkpoint 2026-11-17 17:10 UTC

- T-I2-07 and T-I2-08 ACCEPTED, PR #17 and PR #16 merged (`f23e080`). Both Sonnet workers. Lead verified both together
  in a local merge (`ta-worktrees/lead-0708`, identical to the merged result except one prettier line):
  `make lint` ok; `make test` all units (gateway 231, web 163, execution 151, outcomes 181, management 271, tools 23);
  `make audit` clean (gateway argon2/ioredis/prom-client, web); `make up` all healthy; `make integration-gateway` 42/42;
  `make compose-check` ok (also after the merge); memory gateway 54/192, web 6.5/48, redis 11/64 MiB.
  Browser on the real stack: wrong password -> `login-error`, no cookie; login -> chart connected, cookie not readable
  by JS; M1/M5 >= 300 candles; run-start -> `running` in 5 s, start disabled; events 1..3 M5, 25 min apart, equal to
  `marker-times`; reload restores run and markers; `docker compose restart gateway` -> `reconnecting` -> `connected`
  without reload, markers equal events (4); run-stop -> `stopped`, markers kept, start enabled; logout -> login form,
  REST 401; no CSP console errors; audit lines `login_failed`, `login`, `logout`, no password in logs. Two error lines
  in the gateway log (probably from the restart; logs gone after down): recheck in T-I2-09.
  Not covered by the lead: AC-I2-04 idle timeout timing, AC-I2-10 buffer overflow (automated in T-I2-10).
- LEAD FIXES on `task/T-I2-07`: two flaky gateway tests (changed-signature unit test replaced the last char with a fixed
  'A', unchanged in 1 of 64 runs; runs-subscription integration test counted live candle frames), plus prettier.
  Record in the iteration report (worker verification missed them).
- T-I2-07 deviations: candles 4xx pass-through; readiness `kafka_consumers` + `redis` (market_data removed); upstream
  401/403 -> 502; kafka smoke as admin; new required secret files; session check every min(60 s, idle/3).
  CR-T-I2-07-1 open (403 meaning, `session_expired` not detectable after a gateway restart, readiness keys, Redis prefix).
- T-I2-08 deviations: reconnect delay capped at exactly 15 s after jitter; first connect failure counts as attempt 1;
  latest run by `created_at`; failed WS attempt checks `GET /session`; freshness from generator build args; vitest
  `--no-file-parallelism`.
- Accepted: 01..08. Next: 09, 10, 11.

## Resumed 2026-11-17 15:55 UTC

- T-I2-08 worker reports PARTIAL (PR #16, `41e2110`): make lint/test exit 0 (web 163 tests), image builds, browser
  check against a stub gateway (login, timeframes, start/stop, reload, no CSP errors). Not run: gateway restart and
  AC-I2-03..08/10 with the real gateway. Reconnect delay now capped at exactly 15 s after jitter. Decision: keep PR #16
  open, build T-I2-07 now, then verify 08 end to end on the real stack with 07, merge both.
- T-I2-07 worker started, branch `task/T-I2-07` from `39f3488`.

- After a reboot and the limit reset (5-hour 8 %, weekly 36 %). T-I2-08 worker (a60f8a3f393098555) resumed from
  `a554747`, told to merge `origin/integration/i2` first and to justify or fix the 18 s reconnect delay. Then T-I2-07.

## PAUSED BY LIMIT 2026-11-17 13:25 UTC

- 5-hour limit 82 % and rising fast (+8 in 7 min with one worker); paused early to stay below 90 %. Resets 15:20 UTC
  (16:20 local). Nothing running: no workers, no containers.
- `task/T-I2-08` = `a554747` (wip, pushed, no PR). Code and most unit tests written, NOTHING run yet (lint, typecheck,
  vitest, image build, CSP). Left: MarketFeed feed test, component tests (3 events in one M15 candle, login/logout,
  401, freshness, time zone), mock-gateway server.mjs and README, `make lint-web`/`make test-web`, image build, CSP
  check, report, PR. Decisions to review: run precedence by `created_at`; reconnect jitter added AFTER the 15 s cap
  (delays up to 18 s: check against `ws-protocol.md`); freshness from generator build args (Dockerfile and compose
  build args `GENERATOR_CANDLE_INTERVAL_MS`, `GENERATOR_UPDATES_PER_CANDLE`).
- Resume: SendMessage to agent a60f8a3f393098555 (T-I2-08) if the session survived, otherwise a fresh Sonnet worker
  from the WIP branch; it must merge `origin/integration/i2` first. Then T-I2-07 (gateway), then 09, 10, 11.

## Checkpoint 2026-11-17 13:25 UTC

- T-I2-02 ACCEPTED, PR #15 merged. Sonnet worker; lead merged `origin/integration/i2` into the branch (clean) so
  strategy-execution `/metrics` was included. Lead re-ran under the lock: lint-tools/test-tools ok; `make up` 121 s,
  prometheus/loki/alloy/grafana healthy, 0 unhealthy; Loki by `service` label: market-data 20, gateway 5, kafka 20
  lines; Prometheus `up` 1 for prometheus, rabbitmq and all 6 application targets with `/metrics`, 0 only for gateway
  (T-I2-07); 9090 401 / 200 with admin; Grafana `/` 302 to /login, search 401, with admin dashboard
  `Trader Assistant`; `docker compose logs gateway` prints; 0 socket or /var/lib/docker mounts; memory grafana 86/192,
  loki 79/192, alloy 66/128, prometheus 27/192 MiB; `make compose-check` ok (also after the merge). CI green.
- T-I2-02 deviations for the summary: GELF logging; `service` label from `com.docker.compose.service`; every scraped
  container joined the `observability` network; acceptance profile got GELF too; Prometheus healthcheck with auth
  header; Alloy healthcheck via bash /dev/tcp; `tools/compose-check/compose_check/table.py` changed.
- CR-T-I2-02-1 open: design says Prometheus scrapes eight application containers, only seven expose `/metrics` (web
  has none).
- Accepted: 01, 02, 03, 04, 05, 06. Running: T-I2-08 worker (a60f8a3f393098555), branch `task/T-I2-08` from
  `4aa471a`; real gateway (T-I2-07) not built yet, worker uses a contract mock. Next: 07, then 09, 10, 11.

## Checkpoint 2026-11-17 12:50 UTC

- T-I2-06 ACCEPTED, PR #14 merged. Sonnet worker. Lead re-ran under the lock: lint strategy-execution + boundaries +
  `make contracts` (0 failures), unit 151 passed, `make audit` clean (incl. new pika, prometheus-client); whole-stack
  `make up` all strategy services healthy. FIRST END-TO-END FLOW: POST run via strategy-management -> `running` after
  7 s -> 2 MARKER events (sequence 1, 2) in strategy-outcomes after 2 min -> memory 5 min after start: execution
  63.6 / 384, management 36.6 / 160, worker 20.1 / 96 MiB -> POST stop 202 `stopping` -> `stopped`/`user_request`
  `state_version` 4; 0 error lines; `make integration-strategy-execution` 6 passed (135 s); `make compose-check` ok
  (also after the merge). CI green.
- T-I2-06 deviations for the summary: Makefile `integration` no longer stops market-data / restarts
  strategy-execution; `INTEGRATION_FLAGS_strategy-execution`; old `test_strategy_run.py` replaced; Kafka smoke as admin;
  mypy ignore for pika (no stubs); `mode: historical` -> `start_rejected`; handled command ids and run records kept in
  memory without a bound (review in T-I2-11); Kafka without compression; STRATEGY_* variables removed, MAX_LIVE_RUNS.
- Running: T-I2-02 worker (a450ea1a11cda0bc4), branch `task/T-I2-02` from `577aff8`. Next: 08, 07, then 09, 10, 11.

## Checkpoint 2026-11-17 12:05 UTC

- T-I2-04 ACCEPTED, PR #13 merged. Sonnet worker. Lead re-ran under the lock: `make lint-strategy-management`
  + boundaries (6 services, 0 violations), unit 271 tests, composer audit clean; whole-stack `make up` (both
  containers healthy); POST 202 `starting` M5, again 409 problem+json, `latest` 200, after 65 s `failed`
  `start_timeout` `state_version` 2; `make compose-check` ok (also after the merge); memory after 5 min 36.6 / 160 and
  20.1 / 96 MiB, 0 error log lines; `make integration-strategy-management` 15 tests, 39 assertions (worker container
  stopped first). CI green.
- LINE-BY-LINE CHECK against `contracts/commands.md` (README of the package requires it): all 9 transition rows match
  `Run.php` (illegal transitions throw); start timeout = `failed`/`start_timeout` + `run.stop` in one transaction;
  `executor.started` -> every active run `stopped`/`executor_restarted` in one transaction; `state_version` +1 per
  change, starts at 1; outbox written in the state transaction, relayed in commit order, marked sent only after
  publisher confirm (RabbitMQ) / delivery report with acks=all (Kafka); rule 3 (misfit status warned and ignored,
  `running` for terminal sends `run.stop`); rule 4 (stop on `stopping` resends `run.stop`); invalid message
  dead-lettered; database unavailable retried from 1 s, dead-lettered after 5 attempts. Deviation: the retry holds the
  message in the worker's memory instead of requeueing it, so the attempt count restarts after a worker restart.
- CR-T-I2-04-1 open (informational): example `message_id` not the UUIDv5; `commands.md` silent on stopped/failed
  without reason and on unknown runs.
- T-I2-04 deviations for the summary: DBAL plus own outbox instead of ORM/Messenger; ext-amqp 2.1.2; Kafka without
  compression; `make integration-strategy-management` needs `strategy-management-worker` stopped first (it consumes the
  status queue): fix in T-I2-09 or T-I2-11.
- Running: T-I2-06 worker (a185119cc7c8ce6c8), branch `task/T-I2-06` from `89c2e77`. Next: verify 06, then 02, 08, 07.

## Checkpoint 2026-11-17 11:40 UTC

- T-I2-03 ACCEPTED, PR #12 merged (`7df2517`). Sonnet worker. Lead re-ran under the lock (two short sections):
  `make lint`, `make test`, `make audit` (all services), `make clean`/secrets/`make up` (98 s, all ready),
  market-data first start < 1 s after the database was up (4500 M1, 5700 rows), M1/M5/M15 300 candles each, sorted,
  unique, 0 errors against `candle.schema.json`; GBPUSD 404; `make integration-market-data` ok 12.2 s;
  `make compose-check` ok (also after the merge); memory after 5 min 13.3 MiB / 96, postgres 61.4 / 320; 0 error log
  lines. CI green.
- T-I2-03 deviations for the summary: Kafka producer without compression (broker cannot load Snappy native lib,
  read-only no-exec /tmp: T-I2-01 gap, every Kafka producer must avoid Snappy until fixed); M1 always served;
  `HISTORY_CAPACITY` removed, optional `DATABASE_SCHEMA`; own migration runner instead of golang-migrate; Makefile
  `INTEGRATION_FLAGS_market-data`. Known limitation: a crash between the M1 and the M5/M15 store leaves that aggregate
  unclosed after restart.
- Improvement for T-I2-11: `make audit` compiles govulncheck on every run (load spike); cache or pin a binary.
- OWNER RULE: load average below 3, also during lead verification (COMPOSE_PARALLEL_LIMIT=1, GOMAXPROCS=2, --cpus 1,
  nice). Added to WORKER-RULES.md.
- Running: T-I2-04 worker (a9f68c4ee0f789379), local commits after the merge, CR-T-I2-04-1 written, integration tests
  written, unit suite had hanging frozen-clock tests (fix unverified). Next: verify 04, then 02, 06 + 08, 07.

## Resumed 2026-11-17 10:25 UTC

- DISK FIXED 2026-11-17 ~11:10 UTC: owner grew `/` (sda2) from 37 to 56 GB into the unallocated 20 GB, swap sda3
  recreated at the end with the same UUID. 25 GB free (55 %).
- After the reboot and the limit reset (5-hour 3 %, weekly 25 %). Disk 12 GB free. One worker at a time to slow the
  burn and avoid lock starvation: T-I2-03 worker (af00eb8a04f28c927) resumed from `e3f0b9f`, told to merge
  `origin/integration/i2` first. T-I2-04 (`8eda9f5`) waits until T-I2-03 is verified.

## PAUSED BY LIMIT 2026-11-17 06:37 UTC

- 5-hour limit 89 % (resets 10:20 UTC = 11:20 local); weekly all 23 %. Two Sonnet workers plus the lead burned about
  20 points per 15 minutes. Nothing is running: no workers, no containers, no builds.
- `integration/i2`: T-I2-01 and T-I2-05 accepted and merged. `main` = `62f41ae` untouched.
- `task/T-I2-03` = `e3f0b9f` (pushed, no PR, no report). Written: domain (Aggregator, Timeframe, ServedStreams),
  PostgresCandleStore + migration runner, history loader, metrics, 404, compose entry, integration tests. Worker
  verified only `make lint-market-data` and `make test-market-data`. NOT run: `make up`, 60 s first start, curl checks,
  integration test, memory. Outside allowed paths: `Makefile` (integration-% mounts `deploy/secrets`; conflicts with
  the T-I2-05 change already merged: use `INTEGRATION_FLAGS_<service>`), `integration/kafka_smoke_test.go` (admin
  auth). Known limitation: a crash between the M1 store and the M5/M15 store is not repaired at start (review).
- `task/T-I2-04` = `8eda9f5` (wip, pushed, no PR, no report). Written: Run aggregate + TransitionTableTest matrix,
  use cases, DBAL repository, own outbox table, AMQP/Kafka adapters, HTTP controller, worker, Dockerfile, compose
  entries, Makefile changes. Unit suite last passed at 217 tests; ~45 newer tests unverified. Left: unit suite, lint,
  composer audit, integration tests (not written), stack checks, report with the transition-row table, PR, and
  CR-T-I2-04-1 (not written: `message_id` of example `run-message.state-changed.json` is not the UUIDv5; `commands.md`
  silent on stopped/failed status without reason and on a status for an unknown run). Deviations: DBAL instead of ORM,
  own outbox instead of Messenger.
- Resume: continue both workers by SendMessage (agents af00eb8a04f28c927 = 03, a9f68c4ee0f789379 = 04) if the session
  survived, otherwise fresh Sonnet workers from the WIP branches. Both must first merge `origin/integration/i2`.
  Lesson: the lead's 25-minute verification under the lock starved worker 03; split lead verification into two shorter
  locked sections. Consider one worker at a time to slow the burn.
- DISK: owner allowed the lead to remove project Docker images and cache (2026-11-17). Removed iteration 1 leftover images and all build cache (`docker builder prune -af`, 9.8 GB): 12 GB free of 37 GB (67 %). First builds after this are cold (slower, more CPU).
  Check `df -h /` before image builds. OWNER RULE (2026-11-17): when cleaning, remove only unused images; never remove
  the latest version of an image the project needs (compose `image:` entries, `trader-assistant-dev-*` tooling,
  pinned base images in use). Below 5 GB free: tell the docs session first, do not delete on own initiative.

## Checkpoint 2026-11-17 06:35 UTC (latest)

- DISK: the root file system (37 GB) reached 100 % at 06:28 UTC (Docker images 12 GB, build cache 13.9 GB). The lead
  freed 4 GB with `docker builder prune -f` (unused build cache only); now 3.7 GB free (90 %). Removing old images was
  denied by the permission classifier: the owner decides. Risk for T-I2-02 (new images), T-I2-04, T-I2-10.
- T-I2-05 ACCEPTED, PR #11 merged (Sonnet worker, 54 min, ~342k tokens). Lead re-ran under the lock: `make lint`,
  `make test`, `make audit`, `make clean`/secrets/`make up` (10 containers healthy), `make compose-check`,
  `make integration-strategy-outcomes` (11 tests, 36 assertions): all exit 0. Empty-run REST answer valid. Memory after
  5 min: strategy-outcomes 91 MiB / 160 (worker measured 36: differs, re-measure in T-I2-09), worker 20 / 96.
  CI green (6 min 28 s) before the merge. `make compose-check` after the merge: ok.
- CR-T-I2-05-1 (open, informational): `event_id` of the contract example is not the UUIDv5 of rule 2 of `streams.md`.
- T-I2-05 deviations to carry into the summary: own migration runner instead of Doctrine Migrations; Monolog without
  the bundle; `ON CONFLICT DO NOTHING` without a conflict target; `details` as jsonb (key order not kept); FrankenPHP
  `setcap -r`; Makefile changed outside allowed paths (SERVICES, integration secrets mount, audit skips vendor/).
- Running: Sonnet workers T-I2-03 (`task/T-I2-03`, from `7f09b87`) and T-I2-04 (`task/T-I2-04`, from `ce80927`).
- Next: verify 03 (rebase on integration first), then 04 (line-by-line review against `contracts/commands.md`), start
  02 when a worker slot frees, then 06 + 08, 07.

## RESUMED 2026-11-17 05:25 UTC (latest)

- Owner said "continue" after the reboot (relayed by the documentation session). No stop deadline now.
- Running: Sonnet workers T-I2-03 (`ta-worktrees/T-I2-03`, `task/T-I2-03`) and T-I2-05 (`ta-worktrees/T-I2-05`,
  `task/T-I2-05`), both from `7f09b87`. Heavy jobs serialised with `flock ta-worktrees/heavy.lock`; common worker
  rules in `ta-worktrees/WORKER-RULES.md` (outside the repo).
- Next: verify and merge 03 and 05 (second merge needs a rebase of `deploy/compose.yaml`), then 04 + 02, 06 + 08, 07.
- Usage at resume: 5-hour 8 % (resets 10:20 UTC), weekly all 13 %.

## STOPPED FOR REBOOT 2026-11-16 21:52 UTC (latest)

- Nothing is running: no workers, no containers, no builds. Volumes kept. Resume only on the owner's word.
- `integration/i2` = merge of PR #10 (`10f67e2`) plus this state commit; `main` = `62f41ae` untouched.
- T-I2-01 ACCEPTED (Sonnet worker, 67 min, ~263k tokens). Lead re-ran from `make clean`: secrets, set-password
  (scripted), `make up` (8 containers healthy, page 200, candles returned), `make compose-check`, `make infra-check`
  (23 PASS, 0 FAIL, 1 SKIP: Kafka UI check needs `make admin-tools-up`; the worker reports 26 PASS with it),
  `make audit`: all exit 0. `git status` after `make secrets` empty. CI of PR #10 green (5 min 34 s) before the merge.
  `make compose-check` after the merge: ok. Not checked by the lead: chart in a browser, Kafka UI login, lint/test
  (CI covers lint/test).
- Tasks 02..11 pending. No worker was started after 21:48 UTC: too little time before the reboot stop.
- Next after resume: pairs 03 + 05, then 04 + 02, then 06 + 08, then 07 (Sonnet workers, worktrees under
  `/home/roman/Documents/projects/trading/ta-worktrees/`). Worktree `T-I2-01` can be removed.

## Notes for later tasks (from T-I2-01)

- For T-I2-11 hardening / a change request: Kafka `super.users=User:admin;User:ANONYMOUS` (ANONYMOUS = the plaintext
  broker and controller listeners bound to 127.0.0.1 inside the container); `docs/design.md` says `admin` is the only
  super user. Decide: SASL on those listeners or a documented exception.
- CR-T-I2-01-1 (open): Redis key prefix of the `gateway` ACL user is unspecified; provisional `session:*`
  (`SESSION_KEY_PATTERN` in `deploy/redis/start.sh`). T-I2-07 must use `session:<sha256>` or change the constant.
- T-I2-02 must update `tools/compose-check/compose_check/table.py` when services join the `observability` network.
- T-I2-09: `make integration`, the `acceptance` Compose service and `services/*/dev/integration.sh` still use
  unauthenticated Kafka. `tools/dev/lint.sh` and `tools/dev/test.sh` do not run `tools/secrets` and
  `tools/compose-check` tests yet.
- Kafka `admin` SCRAM credential is written when the data dir is formatted: changing it needs `make clean`. An
  iteration 1 Kafka volume must be removed with `make clean`.
- Limits now: strategy-execution 384 MiB, gateway 192 MiB. kafka-ui (profile) 301 / 320 MiB: close to the limit.
- Resources: load average reached ~5-6 during the worker's and the lead's `make up` builds on 4 cores (above the
  target of 3). After resume: one image-building job at a time.
- Usage at stop: 5-hour 37 %+ (resets 01:30 UTC), weekly all 11 %.
