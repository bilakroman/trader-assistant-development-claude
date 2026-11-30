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
    if [[ "${service}" =~ ${one_shot_pattern} ]]; then
      [[ "${state}" == "exited" && "${exit_code}" == "0" ]] && continue
    elif [[ "${health}" == "healthy" || ( -z "${health}" && "${state}" == "running" ) ]]; then
      continue
    fi
    echo "${service} (state=${state}, health=${health:-none}, exit=${exit_code})"
  done < <(${COMPOSE} ps -a --format '{{.Service}}|{{.State}}|{{.Health}}|{{.ExitCode}}')
}

# market-data exits with code 2 in replay mode when nothing is imported for the instrument (NC-I3-01): waiting longer is useless.
# The container restarts by policy, so its current state is often `running` between two exits; `compose ps` even reports exit
# code 0 while it restarts. The container's past `die` events are read instead: one exit with code 2 is enough.
no_imported_data_exit_code=2
market_data_without_data() {
  local container_id created exit_codes
  container_id="$(${COMPOSE} ps -a -q market-data)"
  [[ -n "${container_id}" ]] || return 1
  created="$(docker inspect -f '{{.Created}}' "${container_id}" 2>/dev/null)" || return 1
  exit_codes="$(docker events --since "${created}" --until "$(date +%s)" --filter "container=${container_id}" \
    --filter event=die --format '{{index .Actor.Attributes "exitCode"}}' 2>/dev/null)" || return 1
  grep -qx "${no_imported_data_exit_code}" <<<"${exit_codes}"
}

deadline=$((SECONDS + timeout_s))
while true; do
  if market_data_without_data; then
    echo "market-data exited with code ${no_imported_data_exit_code}: no imported candles for the instrument; run 'make import-histdata HISTDATA_DIR=<directory with the CSV files>' and start again" >&2
    exit 1
  fi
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
