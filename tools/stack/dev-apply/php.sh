#!/bin/sh
# Applies a change of a PHP service of the dev project: the code is bind-mounted, so a restart of that one container
# re-reads it (migrations run, the tmpfs cache is rebuilt). No other container is touched. DEV_COMPOSE is the compose
# command line of the dev project (set by the make target).
set -eu
service=${1:?usage: php.sh <service>}
: "${DEV_COMPOSE:?DEV_COMPOSE (the compose command of the dev project) is not set: run this through make dev-apply}"
here=$(dirname "$0")

started=$(date +%s%N)
# shellcheck disable=SC2086 # DEV_COMPOSE is a command line
$DEV_COMPOSE restart "$service"
"$here/wait-healthy.sh" "$service"
echo "dev-apply: $service applied in $(( ($(date +%s%N) - started) / 1000000 )) ms"
