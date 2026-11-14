# strategy-execution

Python service: strategies and one run process per strategy run (`docs/design.md`). Layers:
`domain/`, `application/`, `adapters/`, `entrypoints/`. Implemented by task T-I1-03; this
directory currently holds the toolchain and the Kafka client smoke test.

## Toolchain convention

- `requirements.in` / `requirements.txt`: runtime dependencies and their hash lock
  (`pip-compile --generate-hashes`); `requirements-dev.in` / `requirements-dev.txt`: ruff, mypy, pytest.
- `dev/Dockerfile`: toolchain image (Python 3.12.16, locked dependencies); the Makefile builds it
  with this directory as context and mounts the directory at `/work`.
- `make lint-strategy-execution` runs `dev/lint.sh` (ruff format and lint, `mypy --strict`).
- `make test-strategy-execution` runs `dev/test.sh` (pytest, unit tests, no broker).
- `make integration-strategy-execution` runs `dev/integration.sh` (pytest marker `integration`)
  attached to the compose network with `KAFKA_BOOTSTRAP=kafka:9092`; needs `make up` first.
- Unit tests live in `tests/unit/`, integration tests in `tests/integration/`.
- The runtime `Dockerfile` of the service is written by T-I1-03.

`tests/integration/test_kafka_smoke.py` creates a temporary topic, produces and consumes one
message with `confluent-kafka`, then deletes the topic.
