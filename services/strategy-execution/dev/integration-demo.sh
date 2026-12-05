#!/bin/bash
# Runs tests/integration/test_demo_strategies.py against a private Kafka-only compose project with throwaway secrets.
# Usage (from the repository root, under the host lock):  PROJECT=ta-test-03 services/strategy-execution/dev/integration-demo.sh
# The SAME secrets directory is mounted into the broker (through a compose override) and into the test container
# at /run/secrets; the directory and the project are removed at the end. Touches nothing but its own project.
set -eu
PROJECT="${PROJECT:-ta-test-03}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
WORK="$(mktemp -d)"
SECRETS="${WORK}/secrets"
NAMES="kafka_admin_password kafka_market_data_password kafka_strategy_execution_password kafka_strategy_management_password kafka_strategy_outcomes_password kafka_gateway_password"
COMPOSE=(docker compose -p "${PROJECT}" -f "${ROOT}/deploy/compose.yaml" -f "${WORK}/override.yaml" --env-file "${ROOT}/deploy/.env.example")

mkdir -p "${SECRETS}"
chmod 755 "${WORK}" "${SECRETS}"
{
  echo "services:"
  echo "  kafka:"
  echo "    ports: !reset []"
  echo "secrets:"
} > "${WORK}/override.yaml"
for name in ${NAMES}; do
  head -c 18 /dev/urandom | base64 | tr -d '/+=\n' > "${SECRETS}/${name}"
  chmod 644 "${SECRETS}/${name}"
  printf '  %s:\n    file: %s/%s\n' "${name}" "${SECRETS}" "${name}" >> "${WORK}/override.yaml"
done

cleanup() {
  "${COMPOSE[@]}" down -v --remove-orphans > /dev/null 2>&1 || true
  rm -rf "${WORK}"
}
trap cleanup EXIT

"${COMPOSE[@]}" up -d --pull never --no-build kafka kafka-init
for _ in $(seq 1 60); do
  [ "$(docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' "${PROJECT}-kafka-init-1")" = "exited 0" ] && break
  sleep 5
done

docker build -q -f "${ROOT}/services/strategy-execution/Dockerfile" --target dev -t trader-assistant-dev-strategy-execution:local \
  "${ROOT}/services/strategy-execution" > /dev/null
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp --cpus 1 --network "${PROJECT}_backend" \
  -e KAFKA_BOOTSTRAP=kafka:9092 -e SECRETS_DIR=/run/secrets \
  -v "${SECRETS}:/run/secrets:ro" -v "${ROOT}/services/strategy-execution:/work" -v "${ROOT}/contracts:/contracts:ro" \
  -w /work trader-assistant-dev-strategy-execution:local \
  python -m pytest -q -m integration tests/integration/test_demo_strategies.py
