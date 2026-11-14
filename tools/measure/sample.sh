#!/bin/sh
# Samples the containers of the compose project on the host and writes JSON lines to stdout:
# one line of limits per container, then SAMPLES lines of `docker stats` per container.
# The stream is analysed by tools/measure in a container that has no Docker access.
# Environment: COMPOSE (required), MEASURE_SAMPLES (default 6), MEASURE_INTERVAL_S (default 5).
set -eu

: "${COMPOSE:?COMPOSE must hold the docker compose command line}"
samples="${MEASURE_SAMPLES:-6}"
interval_s="${MEASURE_INTERVAL_S:-5}"

all_ids="$(${COMPOSE} ps -a -q)"
[ -n "${all_ids}" ] || { echo "no containers of this project" >&2; exit 1; }
# shellcheck disable=SC2086
docker inspect --format '{"Name":"{{slice .Name 1}}","MemoryLimitBytes":{{.HostConfig.Memory}},"NanoCpus":{{.HostConfig.NanoCpus}}}' ${all_ids}

running_ids="$(${COMPOSE} ps -q)"
i=0
while [ "${i}" -lt "${samples}" ]; do
  # shellcheck disable=SC2086
  docker stats --no-stream --format '{{json .}}' ${running_ids}
  i=$((i + 1))
  [ "${i}" -lt "${samples}" ] && sleep "${interval_s}"
done
