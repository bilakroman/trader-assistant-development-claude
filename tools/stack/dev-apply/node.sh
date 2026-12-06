#!/bin/sh
# Apply the working copy of one Node service to the dev project: compile it in a one-off container (the service's
# container has no room for the compiler) into <working copy>/services/<service>/dist, then restart that one container.
# Without a running container it only compiles (the first step before `make dev-up`). Usage: node.sh <service>
# Input: DEV_COMPOSE (as in python.sh), DEV_SRC_<SERVICE> (upper case, dashes as underscores; default the repository root).
set -eu

service="${1:?usage: node.sh <service>}"
compose="${DEV_COMPOSE:?DEV_COMPOSE is not set: run this through make dev-apply}"
RESTART_GRACE_S=10
READY_TIMEOUT_S=120
image="trader-assistant/$service:dev"

variable="DEV_SRC_$(printf '%s' "$service" | tr 'a-z-' 'A-Z_')"
default_root="$(cd "$(dirname "$0")/../../.." && pwd)"
source_dir="$(eval "printf '%s' \"\${$variable:-$default_root}\"")/services/$service"

started=$(date +%s%N)
# The same stage and tag as deploy/dev/<service>.yaml: a cache hit when dev-up built it, the build otherwise.
docker build --quiet --target dev --tag "$image" "$source_dir" >/dev/null
mkdir -p "$source_dir/dist"
docker run --rm --user "$(id -u):$(id -g)" --volume "$source_dir:/work" --workdir /work "$image" \
  sh -c 'rm -rf dist/* && npx --no-install tsc -p tsconfig.build.json'

# shellcheck disable=SC2086  # DEV_COMPOSE is a command line of several words
if $compose ps --status running --services | grep -qx "$service"; then
  # shellcheck disable=SC2086
  $compose restart --timeout "$RESTART_GRACE_S" "$service"
  # shellcheck disable=SC2086
  $compose up -d --no-deps --wait --wait-timeout "$READY_TIMEOUT_S" "$service"
  action="applied"
else
  action="compiled (the container is not running)"
fi
finished=$(date +%s%N)
echo "dev-apply: $service $action in $(( (finished - started) / 1000000 )) ms"
