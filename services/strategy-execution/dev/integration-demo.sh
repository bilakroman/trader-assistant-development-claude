#!/bin/bash
# Runs tests/integration/test_demo_strategies.py against a private Kafka-only compose project with throwaway secrets.
# Usage (from the repository root, under the host lock):  PROJECT=ta-test-03 services/strategy-execution/dev/integration-demo.sh
# The throwaway secrets are in secrets/deploy/test/<project> (main working copy), used by the broker (SECRETS_PATH) and
# mounted into the test container at /run/secrets; the directory and the project are removed at the end. Touches nothing
# but its own project.
set -eu
PROJECT="${PROJECT:-ta-test-03}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
WORK="$(mktemp -d)"
SECRETS="$("${ROOT}/tools/stack/secrets-root.sh")/deploy/test/${PROJECT}"
NAMES="kafka_admin_password kafka_market_data_password kafka_strategy_execution_password kafka_strategy_management_password kafka_strategy_outcomes_password kafka_gateway_password"
COMPOSE=(docker compose -p "${PROJECT}" -f "${ROOT}/deploy/compose.yaml" -f "${WORK}/override.yaml" --env-file "${ROOT}/deploy/.env.example")

# Only a test project and only its own secrets directory (tools/stack/guard.sh).
"${ROOT}/tools/stack/guard.sh" "${PROJECT}" "${SECRETS}"
(umask 077 && mkdir -p "${SECRETS}")
chmod 700 "${SECRETS}"
export SECRETS_PATH="${SECRETS}"
{
  echo "services:"
  echo "  kafka:"
  echo "    ports: !reset []"
} > "${WORK}/override.yaml"
for name in ${NAMES}; do
  head -c 18 /dev/urandom | base64 | tr -d '/+=\n' > "${SECRETS}/${name}"
  chmod 644 "${SECRETS}/${name}"
done

cleanup() {
  "${COMPOSE[@]}" down -v --remove-orphans > /dev/null 2>&1 || true
  rm -rf "${WORK}" "${SECRETS}"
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
