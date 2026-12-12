# infra-check

`make infra-check` checks what an account must **not** be able to do in a running stack (databases, Kafka,
RabbitMQ, Redis, administrator endpoints on `127.0.0.1`). Start the stack first (`make up`).

It reads the passwords from `SECRETS_DIR` (default: `secrets/deploy/prod/` of the main working copy) and uses the host ports
of the working stack; `PROJECT` only picks the containers and the network. It is therefore meant for the working
stack. It starts throwaway client containers (pulling their images when missing) and tries to create a Kafka topic and
a Redis key that must be refused.

## Result

One `PASS  <check>` or `FAIL  <check>` line each (`SKIP` for Kafka UI when it is not running), then
`infra-check: all checks passed` (exit 0) or `infra-check: <n> check(s) failed` (exit 1; `make` exits 2). No file.

## Background

Yes. Described by reading the script: it was not run (it needs the working stack).
