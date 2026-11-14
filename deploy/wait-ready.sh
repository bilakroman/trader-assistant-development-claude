#!/usr/bin/env bash
# Waits until every container of the compose project is ready or the timeout expires.
# Ready: healthy; running without a health check; or a one-shot "*-init" container that exited 0.
# On timeout prints the containers that are not ready and exits 1.
# Environment: COMPOSE (compose command, required), WAIT_TIMEOUT_S (default 180), WAIT_INTERVAL_S (default 2).
set -uo pipefail

: "${COMPOSE:?COMPOSE must hold the docker compose command line}"
timeout_s="${WAIT_TIMEOUT_S:-180}"
interval_s="${WAIT_INTERVAL_S:-2}"
one_shot_pattern='-init$'

not_ready() {
  local line service state health exit_code
  while IFS='|' read -r service state health exit_code; do
    [[ -z "${service}" ]] && continue
    if [[ "${health}" == "healthy" ]]; then continue; fi
    if [[ -z "${health}" && "${state}" == "running" ]]; then continue; fi
    if [[ "${service}" =~ ${one_shot_pattern} && "${state}" == "exited" && "${exit_code}" == "0" ]]; then continue; fi
    echo "${service} (state=${state}, health=${health:-none}, exit=${exit_code})"
  done < <(${COMPOSE} ps -a --format '{{.Service}}|{{.State}}|{{.Health}}|{{.ExitCode}}')
}

deadline=$((SECONDS + timeout_s))
while true; do
  pending="$(not_ready)"
  if [[ -z "${pending}" ]]; then
    echo "all containers are ready"
    exit 0
  fi
  if ((SECONDS >= deadline)); then
    echo "not ready after ${timeout_s}s:" >&2
    echo "${pending}" >&2
    exit 1
  fi
  sleep "${interval_s}"
done
