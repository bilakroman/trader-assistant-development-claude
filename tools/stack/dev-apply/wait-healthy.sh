#!/bin/sh
# Waits until the container of one service of the dev project is healthy. DEV_COMPOSE is the compose command line of
# the dev project (set by the make target); the only argument is the service.
set -eu
service=${1:?usage: wait-healthy.sh <service>}
: "${DEV_COMPOSE:?DEV_COMPOSE (the compose command of the dev project) is not set: run this through make dev-apply}"
WAIT_TIMEOUT_S=${WAIT_TIMEOUT_S:-120}
POLL_INTERVAL_S=${POLL_INTERVAL_S:-1}

deadline=$(( $(date +%s) + WAIT_TIMEOUT_S ))
while :; do
  # shellcheck disable=SC2086 # DEV_COMPOSE is a command line
  container=$($DEV_COMPOSE ps -q "$service")
  if [ -n "$container" ]; then
    status=$(docker inspect --format '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' "$container")
    case "$status" in
      "running healthy") exit 0 ;;
      "exited "* | "dead "*) echo "dev-apply: $service stopped; see: $DEV_COMPOSE logs --tail 50 $service" >&2; exit 1 ;;
    esac
  fi
  if [ "$(date +%s)" -ge "$deadline" ]; then
    echo "dev-apply: $service is not healthy after ${WAIT_TIMEOUT_S}s; see: $DEV_COMPOSE logs --tail 50 $service" >&2
    exit 1
  fi
  sleep "$POLL_INTERVAL_S"
done
