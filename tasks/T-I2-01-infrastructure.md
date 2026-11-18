# T-I2-01 Infrastructure, secrets and broker accounts

Complexity: standard
Depends on: -

## Goal

The infrastructure of iteration 2 runs with its own accounts and secrets:
PostgreSQL, RabbitMQ, Redis, Kafka with SASL/SCRAM and ACLs, the secret tooling
and the new Makefile targets. Application services are not changed yet,
except for the Kafka credentials every existing Kafka client now needs.

## Allowed paths

`deploy/**` (except `deploy/observability/**`), `Makefile`, `tools/secrets/**`,
`tools/compose-check/**`, `.github/workflows/**`, `.gitignore`, and in
`services/market-data`, `services/strategy-execution`, `services/gateway` only
the Kafka client configuration (SASL settings read from `KAFKA_USERNAME` and
`KAFKA_PASSWORD_FILE`).

## Contracts

`contracts/streams.md` (topics, retention, accounts and ACLs),
`contracts/commands.md` (topology, accounts).

## Deliverables

1. `make secrets` and `make set-password` as in `docs/design.md`; secret
   templates `deploy/secrets/*.example`; `deploy/secrets/*` git-ignored except
   the templates.
2. Compose services `postgres` (one database and one account per service from
   `deploy/postgres/init`, the superuser password from its secret), `rabbitmq`
   (config file, watermark), `rabbitmq-init` (vhost `trader`, accounts and
   permissions, exchanges, queues with dead-lettering, bindings, `guest`
   removed), `redis` (password, `maxmemory`, no persistence).
3. Kafka: SASL/SCRAM-SHA-512 on the internal listener, ACL authorizer, super
   user only for `kafka-init`; `kafka-init` creates the three topics with the
   retention of `streams.md`, the SCRAM accounts and the ACLs. Existing
   clients authenticate.
4. `make compose-check`, `make audit`; CI runs `make audit` in addition to the
   iteration 1 checks.
5. Limits, health checks and start order of `docs/design.md` for every
   container this task touches.
6. Administrator access of `docs/design.md` for PostgreSQL, RabbitMQ, Redis
   and Kafka (`admin` accounts, published ports on `127.0.0.1`, Redis ACL
   users), the optional `admin-tools` profile with Kafka UI,
   `make admin-info`, `make admin-tools-up`, `make admin-tools-down`.

## Verification

- `make clean && make secrets && make set-password` (scripted input) and
  `make up` exit 0; all containers healthy; the iteration 1 page still shows
  candles and markers (no login yet).
- `make compose-check` and `make audit` exit 0.
- Scripted negative checks, kept as `tools/infra-check`: an account cannot
  read a database of another service; `market-data` cannot produce to
  `strategy.events.v1`; an unauthenticated Kafka client is refused; `guest`
  cannot log in to RabbitMQ.
- `git status` after `make secrets` shows no secret file as untracked.
- With `admin` credentials: `psql -h 127.0.0.1` lists the databases,
  `redis-cli -h 127.0.0.1 --user admin` answers, the RabbitMQ management page
  opens, a SCRAM Kafka client on `127.0.0.1:9094` lists topics, Kafka UI
  logs in; without the password each is refused.
