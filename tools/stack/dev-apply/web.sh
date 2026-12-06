#!/bin/sh
# Apply the working copy of web to the dev project: build the static files in a one-off container into
# <working copy>/services/web/dist, which the running nginx container serves from a read-only mount; nothing restarts.
# Usage: web.sh [web]   Input: DEV_SRC_WEB (default the repository root).
# Without DEV_COMPOSE only the files are built (the first step before `make dev-up`).
set -eu

service="${1:-web}"
if [ "$service" != "web" ]; then
  echo "dev-apply: web.sh applies web only, not $service" >&2
  exit 2
fi
builder_image="trader-assistant/web-build:dev"
default_root="$(cd "$(dirname "$0")/../../.." && pwd)"
source_dir="${DEV_SRC_WEB:-$default_root}/services/web"

started=$(date +%s%N)
docker build --quiet --target dev --tag "$builder_image" "$source_dir" >/dev/null
mkdir -p "$source_dir/dist"
docker run --rm --user "$(id -u):$(id -g)" --volume "$source_dir:/work" --workdir /work "$builder_image" \
  sh -c 'rm -rf dist/* && npx --no-install vite build'
finished=$(date +%s%N)
echo "dev-apply: web built in $(( (finished - started) / 1000000 )) ms; nginx serves the new files at once"
