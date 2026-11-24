#!/bin/sh
# Writes /tmp/config.json at container start (design-i3.md, web). nginx serves it as /config.json.
# Input: CHART_INSTRUMENT, and UPDATE_INTERVAL_MS and FRESHNESS_FLOOR_MS. When the last two are not
# set they are derived from MARKET_DATA_MODE, GENERATOR_CANDLE_INTERVAL_MS, GENERATOR_UPDATES_PER_CANDLE
# and REPLAY_CANDLES_PER_SECOND with the rules of design-i3.md ("Market data > Configuration").
# A value that is missing or malformed is left out; the page then says which one is missing.
set -eu

OUTPUT="${CONFIG_OUTPUT:-/tmp/config.json}"
REPLAY_FRESHNESS_FLOOR_MS=5000
MILLISECONDS_PER_SECOND=1000

is_number() {
  case "${1:-}" in
    '' | *[!0-9]*) return 1 ;;
    *) return 0 ;;
  esac
}

is_instrument() {
  case "${1:-}" in
    '' | *[!A-Z0-9_]*) return 1 ;;
    *) return 0 ;;
  esac
}

mode="${MARKET_DATA_MODE:-generator}"
interval="${UPDATE_INTERVAL_MS:-}"
floor="${FRESHNESS_FLOOR_MS:-}"

if [ -z "$interval" ]; then
  if [ "$mode" = "replay" ]; then
    rate="${REPLAY_CANDLES_PER_SECOND:-5}"
    if is_number "$rate"; then
      # Rate 0 means no pauses: the floor decides what is silence.
      if [ "$rate" -eq 0 ]; then interval=1; else interval=$((MILLISECONDS_PER_SECOND / rate)); fi
    fi
  else
    candle_ms="${GENERATOR_CANDLE_INTERVAL_MS:-2000}"
    updates="${GENERATOR_UPDATES_PER_CANDLE:-4}"
    if is_number "$candle_ms" && is_number "$updates" && [ "$updates" -gt 0 ]; then
      interval=$((candle_ms / updates))
    fi
  fi
fi

if [ -z "$floor" ]; then
  if [ "$mode" = "replay" ]; then floor="$REPLAY_FRESHNESS_FLOOR_MS"; else floor=0; fi
fi

entries=""
add_entry() {
  if [ -n "$entries" ]; then entries="$entries,"; fi
  entries="$entries$1"
}

if is_instrument "${CHART_INSTRUMENT:-}"; then add_entry "\"instrument\":\"$CHART_INSTRUMENT\""; fi
if is_number "$interval" && [ "$interval" -gt 0 ]; then add_entry "\"update_interval_ms\":$interval"; fi
if is_number "$floor"; then add_entry "\"freshness_floor_ms\":$floor"; fi

printf '{%s}\n' "$entries" >"$OUTPUT"
echo "{\"timestamp\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\",\"level\":\"info\",\"service\":\"web\",\"message\":\"runtime configuration written\"}"
