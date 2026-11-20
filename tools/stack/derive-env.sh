#!/usr/bin/env bash
# Prints the web variables that Compose cannot compute, as KEY=VALUE lines (docs/design-i3.md, "Market data > Configuration"):
#   UPDATE_INTERVAL_MS   generator: GENERATOR_CANDLE_INTERVAL_MS / GENERATOR_UPDATES_PER_CANDLE; replay: 1000 / REPLAY_CANDLES_PER_SECOND
#   FRESHNESS_FLOOR_MS   generator: 0; replay: 5000
# Usage: derive-env.sh ENV_FILE... ; later files win over earlier ones and the environment wins over every file (except these two outputs: they are always derived).
# With REPLAY_CANDLES_PER_SECOND=0 (no pauses) the update interval is 0.
set -euo pipefail

readonly MS_PER_SECOND=1000
readonly REPLAY_FRESHNESS_FLOOR_MS=5000

declare -A values=()
for file in "$@"; do
  [[ -f "${file}" ]] || continue
  while IFS='=' read -r key value; do
    values["${key}"]="${value}"
  done < <(grep -E '^[A-Z_][A-Z0-9_]*=' "${file}" || true)
done

setting() { # $1 name, $2 default; the environment wins over the files
  local name="$1"
  if [[ -n "${!name+x}" ]]; then printf '%s' "${!name}"; else printf '%s' "${values[${name}]:-$2}"; fi
}

mode="$(setting MARKET_DATA_MODE generator)"
if [[ "${mode}" == "replay" ]]; then
  per_second="$(setting REPLAY_CANDLES_PER_SECOND 5)"
  interval=0
  [[ "${per_second}" -gt 0 ]] && interval=$((MS_PER_SECOND / per_second))
  floor="${REPLAY_FRESHNESS_FLOOR_MS}"
else
  interval=$(($(setting GENERATOR_CANDLE_INTERVAL_MS 2000) / $(setting GENERATOR_UPDATES_PER_CANDLE 4)))
  floor=0
fi
echo "UPDATE_INTERVAL_MS=${interval}"
echo "FRESHNESS_FLOOR_MS=${floor}"
