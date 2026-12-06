#!/bin/sh
# Apply the working copy of one Python service to the dev project: the code is mounted (deploy/dev/<service>.yaml),
# so restarting that one container is the whole apply. Usage: python.sh <service>
# Input: DEV_COMPOSE, the `docker compose` command of the dev project (files and project name), set by `make dev-apply`.
set -eu

service="${1:?usage: python.sh <service>}"
compose="${DEV_COMPOSE:?DEV_COMPOSE is not set: run this through make dev-apply}"
RESTART_GRACE_S=10
READY_TIMEOUT_S=120

started=$(date +%s%N)
# shellcheck disable=SC2086  # DEV_COMPOSE is a command line of several words
if ! $compose ps --status running --services | grep -qx "$service"; then
  echo "dev-apply: $service is not running in the dev project; start it: make dev-up SERVICES=$service" >&2
  exit 1
fi
# shellcheck disable=SC2086
$compose restart --timeout "$RESTART_GRACE_S" "$service"
# shellcheck disable=SC2086  # --no-deps: nothing else is started or recreated; --wait: until the health check passes
$compose up -d --no-deps --wait --wait-timeout "$READY_TIMEOUT_S" "$service"
finished=$(date +%s%N)
echo "dev-apply: $service applied in $(( (finished - started) / 1000000 )) ms"
