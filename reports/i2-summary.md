# Iteration 2 summary

Package: `packages/i2/` of the documentation repository, version 1.1.2 at the end of the iteration (1.0.0 at the
start; 1.1.1 = D-050, commit `af37430`; 1.1.2 = D-051 and D-052, commit `0430aca`). Contracts did not change during
the iteration. Collection branch: `integration/i2`; `main` stays at iteration 1 (`62f41ae`) until the owner confirms
the merge.

## Tasks

| Task | Title | Worker | Status | PR |
| --- | --- | --- | --- | --- |
| T-I2-01 | Infrastructure (Kafka SASL, RabbitMQ, PostgreSQL, Redis, secrets, admin tools) | Sonnet | accepted | #10 |
| T-I2-02 | Observability (Prometheus, Loki, Alloy, Grafana) | Sonnet | accepted | #15 |
| T-I2-03 | market-data: PostgreSQL store, M5/M15 | Sonnet | accepted | #12 |
| T-I2-04 | strategy-management | Sonnet | accepted after a line-by-line check against `commands.md` | #13 |
| T-I2-05 | strategy-outcomes | Sonnet | accepted | #11 |
| T-I2-06 | strategy-execution: command-driven runs | Sonnet | accepted | #14 |
| T-I2-07 | gateway: sessions, proxies, runs channel | Sonnet | accepted; two flaky tests fixed by the lead | #17 |
| T-I2-08 | web: login, timeframes, run control, reconnection | Sonnet | accepted (verified together with T-I2-07) | #16 |
| T-I2-09 | Integration of the full stack | Sonnet | accepted; the browser check and two flaky gateway tests done by the lead | #18 |
| T-I2-10 | Acceptance tests | Sonnet (did not write any service) | accepted on the owner's decision (see below) | #24 |
| T-I2-11 | Defect fixes, hardening, report | lead (complexity `design`), two parts by Sonnet workers | this report | #19-#23, this PR |

Every task was accepted only after the lead re-ran its verification commands on the stack under the host lock. No
task failed verification twice, so none was reassigned to a more capable model. The lead ran on Claude Fable 5.2,
then on Claude Opus 5.5 (owner's model choice).

## Acceptance result

`make acceptance` (T-I2-10 suite, 31 automated rows: AC-I2-01..15, 17, 19..21, NC-I2-01..08 and the iteration 1
checks AC-I1-02, 03, 06, 07, 11):

| Run | Integration commit | Result |
| --- | --- | --- |
| A | `1adfd4a` | 31/31 |
| B | `1adfd4a` | 30/31: AC-I2-10, harness bound too tight under load |
| C | `1adfd4a` | 31/31 (55 min) |
| D | `3215e28` (with PR #23) | 28/31: AC-I2-06, AC-I2-10, AC-I2-19, harness races under load 20-44 |
| Selective | `3215e28`, suite `e02b464` | AC-I2-01 (clean start), AC-I2-06, AC-I2-10, AC-I2-19: all passed |

The task asked for three consecutive green full runs. On the owner's decision (2026-11-18) the two green full runs
A and C plus the selective run on the final configuration replace them: after run C only the health-check intervals
(PR #23, `deploy/compose.yaml`) and the harness of three checks changed, and the selective run covers exactly those.
No run found a product defect after the fixes below. Mutation experiments: removing the access guard of the events
endpoint fails AC-I2-02; keeping an older run's markers fails AC-I2-07.

AC-I2-16 (`make lint`, stack stopped): exit 0, boundary check 6 services, 0 violations (lead, 2026-11-18).
AC-I2-18 (manual): accepted by the owner on 2026-11-18. Login, timeframes, run start/stop, markers (one per M15
candle, as expected with a signal every 25 market minutes), Grafana and the administrator interfaces work. The time
zone of the axis labels could not be judged reliably: the synthetic candles start at `GENERATOR_START_TIME`
(2026-01-05) and run accelerated, so their times are far from the wall clock. Owner: check the axis time zone again
in a later iteration, once candles arrive in real time.

Final clean-state verification of T-I2-11 (lead, 2026-11-18 17:31-17:53 UTC, branch `task/T-I2-11` `98e34b6`, on
the owner's go-ahead; acceptance selective on the owner's decision):

| Command | Result |
| --- | --- |
| `make clean` | exit 0 |
| `make secrets` | exit 0 |
| `make up` | exit 0, 125 s, all containers ready |
| `make lint` (stack stopped) | exit 0, boundary check 6 services, 0 violations |
| `make test` | exit 0 (gateway 236, web 163, strategy-outcomes 185, strategy-management 276, strategy-execution, market-data, tools 23) |
| `make contracts` | exit 0, failures 0 |
| `make audit` | exit 0 |
| acceptance, selective (clean start, AC-I2-01, AC-I2-06, AC-I2-10, AC-I2-19) | exit 0, all four passed |

Load average during this verification stayed between 0.7 and 3.6.

## Defects found and fixed in this iteration

| Defect | Found by | Fix |
| --- | --- | --- |
| PHP services logged nothing after start; AC-I2-12 failed on a quiet stack (CR-T-I2-09-1) | T-I2-09 | D-050: AC-I2-12 creates its own activity; every service logs REST requests, run state changes, strategy events and consumed messages at info (PR #19) |
| strategy-execution exited when RabbitMQ restarted, so a starting run ended `stopped/executor_restarted` (NC-I2-07) | T-I2-10 run 1 | reconnect with backoff 1-15 s, statuses buffered and sent in order, `executor.started` only at process start (PR #21) |
| Kafka health check started a JVM every 15 s | T-I2-10 run 1 | `nc -z` on the internal listener (PR #20) |
| RabbitMQ health check booted an Erlang VM every 10 s | lead | `nc -z` on 5672 (PR #22) |
| Health checks every 5 s spawned a process each (Node, Python among them); 48 % system CPU in acceptance | lead | interval 30 s, start_interval 2 s (PR #23) |
| Unbounded build and tool CPU | lead | tool containers `--cpus 2`, `go build -p 2`, `COMPOSE_PARALLEL_LIMIT=1`, cached govulncheck image (PR #20, T-I2-09) |
| Flaky gateway tests (fixed last character, live candle feed, frame order) | lead | deterministic test inputs, `nextAll` for frames from two topics (PR #17, #18) |
| `make integration` conflicted with the queue consumers on the full stack | T-I2-09 | consumers stopped and restarted around the strategy-management tests (PR #18) |
| Kafka producers failed with Snappy (broker cannot load its native library, no-exec /tmp) | T-I2-03 | every producer without compression (T-I2-03, -04, -06) |

## Hardening review (T-I2-11)

- Secrets only from files: every service reads `<NAME>_FILE`; `git status` stays empty after `make secrets`; the
  acceptance suite runs on throwaway secrets and never reads `deploy/secrets` (AC-I2-14 secret scan of the tree and
  the full history: nothing).
- No secret in logs: after a wrong and a correct login, candles, a run start/stop and logout, Loki (all services,
  15 minutes, 1377 lines) contains none of 18 secret files, the signing key, the owner's password or the session
  cookie id.
- Least privilege: AC-I2-14 checks each service account against foreign databases, topics and queues. One exception:
  Kafka's own loopback listeners run as `ANONYMOUS` with super-user rights (CR-T-I2-11-1, documented exception
  recommended).
- `make audit`: clean (govulncheck, pip-audit, npm audit, composer audit).
- Migrations: no migration file has more than one commit.
- Containers: all 20 Compose services (including profiles) run non-root with `no-new-privileges`; published ports
  only on 127.0.0.1; read-only root file system everywhere except kafka, kafka-init, kafka-ui and rabbitmq, which
  write to paths of their images.

## Resources

See `reports/i2-resources.md`. Memory about 1.07 GiB average for 16 long-running containers (iteration 1: 0.52 GiB
for 5), no container above its limit; kafka is the largest (380 MiB), alloy the closest to its limit (up to 83 %).

### CPU picture

The owner's target is a 1-minute load average below 3 (2-3 core target laptop; the development VM has 6 cores).

| Situation (6-core VM) | Load average |
| --- | --- |
| Idle full stack after the health-check fixes | about 2.8 |
| Acceptance run A / C (before PR #23) | mean 6.9 / 10.4, max 13.4 / 19.8 |
| Acceptance run D (after PR #23) | mean 20.8, max 44.2 |
| Image builds (Go, PHP extensions) | spikes to 20-25 |

During run D a per-process sample showed the Claude desktop app at about 1.3-1.5 cores, containerd and dockerd at
about 0.9 (the suite's Docker operations), Kafka 0.6 and pytest/Chromium about 0.9, with up to 67 % system CPU. The
host share is large, so these figures do not transfer to the target laptop. Not isolated: why run D was higher than
A and C.

## Deviations and substitutions (from the task reports)

- market-data: own migration runner instead of golang-migrate; M1 always served; `HISTORY_CAPACITY` removed;
  optional `DATABASE_SCHEMA` for test isolation; a crash between the M1 and the M5/M15 store leaves that aggregate
  unclosed after restart (graceful stop is safe); request duration logged as `duration_ms` (others `duration_seconds`).
- strategy-management: Doctrine DBAL plus an own outbox table instead of ORM and Messenger; ext-amqp 2.1.2; a retried
  status waits in the worker's memory instead of being requeued (attempt count restarts with the worker); a status
  without a reason stores no `state_reason`; a status for an unknown run is logged and acknowledged.
- strategy-outcomes: own migration runner; Monolog without the bundle; `ON CONFLICT DO NOTHING` without a target;
  `details` as jsonb (key order not kept).
- strategy-execution: `mode: historical` rejected as `start_rejected`; handled command ids kept in memory without a
  bound; status buffer during an AMQP outage bounded at 1000 (oldest dropped with a warning).
- gateway: candles 4xx passed through; readiness keys `kafka_consumers`, `redis`; upstream 401/403 mapped to 502;
  `session_expired` cannot be detected for sessions created before a gateway restart; it does not log each consumed
  Kafka message.
- web: reconnect delay capped at exactly 15 s after jitter; latest run chosen by `created_at`; freshness from build
  arguments.
- Deploy/tooling: GELF logging with the `service` label from the Compose service name; scraped services joined the
  `observability` network; `make outage-strategy-execution` added; `make acceptance` takes about 50-55 minutes.

## Change requests

| CR | Subject | State |
| --- | --- | --- |
| CR-T-I2-01-1 | Redis key space of the gateway account | open, implemented as `session:<sha256>` |
| CR-T-I2-02-1 | design says eight scraped application containers, web has no `/metrics` | open |
| CR-T-I2-04-1 | example `message_id` not the UUIDv5; `commands.md` silent on two status cases | open, informational |
| CR-T-I2-05-1 | example `event_id` not the UUIDv5 | open, informational |
| CR-T-I2-07-1 | meaning of 403, `session_expired` after restart, readiness keys, Redis prefix | open, informational |
| CR-T-I2-09-1 | PHP services silent in logs vs AC-I2-12 | resolved by D-050 (package 1.1.1) |
| CR-T-I2-10-1 | canvas axis labels have no DOM selector | resolved by D-051 (package 1.1.2) |
| CR-T-I2-10-2 | `Europe/Kiev` vs `Europe/Kyiv` | resolved by D-052 (package 1.1.2) |
| CR-T-I2-11-1 | Kafka ANONYMOUS super user on the loopback listeners | open, documented exception recommended |

## Known limitations

- BUG (owner, 2026-11-18, fix in a later iteration): test stacks and the operator's stack share the Compose project
  `trader-assistant` and therefore its volumes. Kafka stores the `admin` SCRAM credential in its data volume when the
  volume is formatted. After `make acceptance` (throwaway secrets) or a stack started from another working copy,
  the operator's `make up` fails: `kafka-init` exits 1 with `SaslAuthenticationException ... invalid credentials`,
  until `make clean` removes the volumes. Found by the owner when starting the stack for AC-I2-18. Fix options: a
  separate Compose project (and volumes) for acceptance and test stacks; `kafka-init` re-applying the `admin` SCRAM
  credential from the current secret; at least `make up` detecting the mismatch and naming `make clean`.

- Acceptance takes about an hour and loads the host heavily; on the 6-core VM the load stays above 3 while it runs.
- `session_expired` audit lines are lost for sessions a restarted gateway never saw.
- One alloy measurement reached 83 % of its 128 MiB limit.
- strategy-execution keeps handled command ids in memory without a bound (one run at a time keeps it small).

## Lead's view: what the MVP package should change

1. Make the CPU budget part of the design: a load target per scenario (idle, run active, acceptance) measured on the
   target laptop, health-check intervals and tool CPU caps as rules in `design.md`, and acceptance run without the
   desktop app in the foreground.
2. Shorten the acceptance suite or split it into a fast gate (about 15 minutes) and a nightly full run; drive its
   Docker operations through fewer, longer-lived processes.
3. Resolve the open informational CRs in the contracts (UUIDv5 examples, `commands.md` status cases, gateway 403 and
   readiness keys, Redis prefix) and decide CR-T-I2-11-1.
4. Separate the acceptance and test stacks from the operator's stack (own Compose project and volumes), see the
   shared-volumes bug under Known limitations.
5. Give alloy more memory headroom or measure it under a heavier log load.
6. Check the chart's time-axis time zone again once candles arrive in real time (owner, AC-I2-18).
7. Keep the process rules that worked: one heavy job at a time under a host lock, the lead re-running every check,
   workers committing WIP every 30 minutes, usage-limit pauses before 90 %.
