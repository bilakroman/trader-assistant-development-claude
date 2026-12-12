#!/bin/bash
# Runs the integration tests of market-data against a private compose project with only PostgreSQL and Kafka, on
# throwaway secrets. For a worker that must not touch the working stack or the shared ta-test project.
# Usage (from the repository root, under the host lock):
#   PROJECT=ta-test-02 services/market-data/dev/integration-stack.sh [go test arguments, for example -run TestImport]
# The throwaway secrets are in secrets/deploy/test/<project> (main working copy), used by the services (SECRETS_PATH)
# and mounted into the test container at /run/secrets; the project, its volumes and the directory are removed at the
# end. Nothing else is touched.
set -eu
PROJECT="${PROJECT:-ta-test-02}"
case "${PROJECT}" in
  ta-test-*) ;;
  *) echo "integration-stack.sh: the project must be named ta-test-<n> (got ${PROJECT})" >&2; exit 1 ;;
esac
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
WORK="$(mktemp -d)"
SECRETS="$("${ROOT}/tools/stack/secrets-root.sh")/deploy/test/${PROJECT}"
NAMES="postgres_admin_password db_market_data_password db_strategy_management_password db_strategy_outcomes_password kafka_admin_password kafka_market_data_password kafka_strategy_execution_password kafka_strategy_management_password kafka_strategy_outcomes_password kafka_gateway_password"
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
  echo "  postgres:"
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

export COMPOSE_PARALLEL_LIMIT=1
"${COMPOSE[@]}" up -d --pull never --no-build postgres kafka kafka-init
for _ in $(seq 1 90); do
  state="$(docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' "${PROJECT}-kafka-init-1" 2>/dev/null || true)"
  [ "${state}" = "exited 0" ] && break
  sleep 3
done
[ "${state}" = "exited 0" ] || { echo "integration-stack.sh: kafka-init did not finish: ${state}" >&2; exit 1; }
for _ in $(seq 1 60); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' "${PROJECT}-postgres-1" 2>/dev/null || true)" = "healthy" ] && break
  sleep 3
done
df -h / | tail -1

docker build -q -f "${ROOT}/services/market-data/Dockerfile" --target dev -t trader-assistant-dev-market-data:local \
  "${ROOT}/services/market-data" > /dev/null
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp --cpus 2 -e GOMAXPROCS=2 --network "${PROJECT}_backend" \
  -e KAFKA_BOOTSTRAP=kafka:9092 -e DATABASE_HOST=postgres \
  -v "${SECRETS}:/run/secrets:ro" -v "${ROOT}/services/market-data:/work" -v "${ROOT}/contracts:/contracts:ro" \
  -w /work trader-assistant-dev-market-data:local sh dev/integration.sh "$@"
