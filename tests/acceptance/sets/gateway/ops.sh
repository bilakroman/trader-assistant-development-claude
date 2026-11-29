# Host operations the checks of the gateway set may request through the bridge (acceptance/bridge.py).
# Sourced by run-set.sh: `set_compose` is the Compose command line of the set's project; FACTS is the facts directory of
# the run (set by run-set.sh after sourcing this file). The arguments of a request arrive as KEY=VALUE words.

GW_WAIT_S=120
GW_NAME_PATTERN='^[a-z0-9-]+$'
GW_BUFFER_PATTERN='^[0-9]+$'

# gw_value KEY PATTERN ARGS...: the value of KEY among the KEY=VALUE arguments, checked against PATTERN.
gw_value() {
  local key="$1" pattern="$2" pair
  shift 2
  for pair in "$@"; do
    if [[ "${pair%%=*}" == "${key}" && "${pair#*=}" =~ ${pattern} ]]; then
      echo "${pair#*=}"
      return 0
    fi
  done
  echo "missing or invalid ${key}" >&2
  return 1
}

# gateway-logs FACT=<name>: the log of gateway so far (JSON lines, no prefix) in facts/<name>.log (audit lines,
# AC-I2-03, AC-I2-04; a service set has no Loki).
gw_logs() {
  local name
  name="$(gw_value FACT "${GW_NAME_PATTERN}" "$@")" || return 1
  set_compose logs --no-color --no-log-prefix gateway >"${FACTS}/${name}.log" 2>&1
}

# gateway-buffer BUFFER=<n>: gateway created again with WS_OUT_BUFFER=<n> (AC-I2-10: 5; 1000 restores the default of
# deploy/compose.yaml) and waited for; the rest of the set is not touched.
gw_buffer() {
  local size
  size="$(gw_value BUFFER "${GW_BUFFER_PATTERN}" "$@")" || return 1
  (export WS_OUT_BUFFER="${size}" && set_compose up -d --no-deps --wait --wait-timeout "${GW_WAIT_S}" gateway)
}

gw_stop() { set_compose stop "$1"; }
gw_start() { set_compose up -d --no-deps --wait --wait-timeout "${GW_WAIT_S}" "$1"; }

declare -A SET_OPS=(
  [gateway-logs]="gw_logs"
  [gateway-buffer]="gw_buffer"
  [stop-market-data]="gw_stop stub-market-data"
  [start-market-data]="gw_start stub-market-data"
)
