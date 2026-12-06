#!/bin/sh
# Applies a change of a Go service of the dev project: rebuilds its image from the working copy and recreates that
# one container (--no-deps leaves its dependencies alone). COMPOSE is the compose command line of the dev project
# (set by the make target).
set -eu
service=${1:?usage: go.sh <service>}
: "${COMPOSE:?COMPOSE (the compose command of the dev project) is not set}"
here=$(dirname "$0")

started=$(date +%s%N)
# shellcheck disable=SC2086 # COMPOSE is a command line
$COMPOSE build "$service"
# shellcheck disable=SC2086
$COMPOSE up -d --no-deps "$service"
"$here/wait-healthy.sh" "$service"
echo "dev-apply: $service applied in $(( ($(date +%s%N) - started) / 1000000 )) ms"
