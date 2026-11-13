# T-I1-01 Repository skeleton and Kafka

Complexity: standard
Depends on: nothing
Blocks: every other task

## Goal

An empty but working repository: layout from `docs/design.md`, Kafka starting
under compose with explicit topics, the Makefile entry points, CI, and proof
that each language's Kafka client works with the pinned broker.

## Allowed paths

Everything except protected paths.

## Deliverables

1. Directory layout exactly as in `docs/design.md`, with a README stub per service.
2. `deploy/compose.yaml` with `kafka` and `kafka-init` only, limits and health
   checks as in `docs/design.md`; `deploy/kafka/create-topics.sh` creating the
   topics of `contracts/streams.md` with their partition and retention settings;
   `deploy/.env.example`.
3. `Makefile` with all targets of `docs/design.md`. Targets whose subject does
   not exist yet succeed with a clear "nothing to do" message.
4. `tools/check-boundaries`: implements the import rules of `docs/design.md`
   for Go, Python and TypeScript sources; has its own tests with one passing
   and one failing fixture per language.
5. `tools/measure`: prints per-container memory and CPU (average and maximum
   over a sampling window) and the configured limits.
6. Client smoke tests, one per backend language, each in its service
   directory: produce one message to a temporary topic on the pinned broker and
   consume it back. These stay in the repository as integration tests.
7. `.github/workflows/ci.yaml`: on pull request runs `make contracts`,
   `make lint`, `make test`. No secrets, read-only token permissions.
8. `CLAUDE.md` containing the single line `@AGENTS.md`.

## Verification

- `make contracts` exits 0.
- `make up` starts Kafka; `kafka-init` exits 0; both topics exist with 1 partition.
- The three client smoke tests pass against the running broker.
- `make lint` and `make test` exit 0.
- `tools/check-boundaries` tests pass.

## Notes

If a recommended Kafka client fails against the pinned broker, pick a
maintained alternative, make its smoke test pass and record the substitution
in the report. Do not change the broker version to suit a client.
