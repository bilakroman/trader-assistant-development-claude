#!/usr/bin/env bash
# Replay-mode flow of T-I3-06 on a running replay stack (see `make integration-replay`): for each demo strategy the
# management service is started with DEFAULT_STRATEGY_ID set, market-data restarts (from-start) and replay_probe.py
# drives one run to the end of the data through the gateway.
# Environment: COMPOSE, NETWORK, SECRETS_PATH (from the Makefile), STRATEGIES (default: the five demo ids).
set -uo pipefail

: "${COMPOSE:?}" "${NETWORK:?}" "${SECRETS_PATH:?}"
readonly PYTHON_IMAGE="python:3.12.16-slim"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly HERE
readonly FIXTURE="${FIXTURE_FILE:-${HERE}/fixtures/EURUSD_M1_utc.csv}"
readonly STRATEGIES="${STRATEGIES:-every-fifth-candle demo-buy demo-sell demo-message demo-h1-direction}"
readonly TIMEOUT_S="${PROBE_TIMEOUT_S:-240}"

status=0
for strategy in ${STRATEGIES}; do
  echo "== ${strategy}"
  DEFAULT_STRATEGY_ID="${strategy}" ${COMPOSE} up -d >/dev/null || { status=1; continue; }
  WAIT_TIMEOUT_S=120 "${HERE}/../../deploy/wait-ready.sh" >/dev/null || { echo "stack not ready" >&2; status=1; continue; }
  ${COMPOSE} restart market-data >/dev/null || { status=1; continue; }
  docker run --rm --network "${NETWORK}" -v "${HERE}:/probe:ro" -v "${SECRETS_PATH}:/secrets:ro" -v "${FIXTURE}:/fixture.csv:ro" \
    -e GATEWAY_URL=http://gateway:8080 -e SECRETS_DIR=/secrets -e FIXTURE_FILE=/fixture.csv -e TIMEOUT_S="${TIMEOUT_S}" \
    -e PYTHONDONTWRITEBYTECODE=1 "${PYTHON_IMAGE}" python -I /probe/replay_probe.py "${strategy}" || status=1
done
exit "${status}"
