# Host operations the checks of the strategy-management set may request through the bridge (acceptance/bridge.py).
# Sourced by run-set.sh: `set_compose` is the Compose command line of the set's project; FACTS is the facts directory of
# the run (set by run-set.sh after sourcing this file). Arguments arrive as KEY=VALUE words (run-set.sh lets only plain
# pairs through); an operation takes only the keys it knows.

SM_WAIT_S=180
# NC-I3-04: how long strategy-management is watched for readiness with an unknown strategy id, and how often (the
# iteration 3 suite watched 40 s in steps of 5 s; the health check of the service probes every 2 s while starting).
SM_NOT_READY_WATCH_S=40
SM_PROBE_STEP_S=5
SM_UNKNOWN_STRATEGY=unknown-strategy
SM_STRATEGY_PATTERN='^[a-z0-9-]+$'

sm_wait() { set_compose up -d --wait --wait-timeout "${SM_WAIT_S}" strategy-management strategy-management-worker; }

# restart-set: the set's whole stack stopped and started again with its volumes (`make down && make up` for this
# service, AC-I2-09): strategy-management, its worker, PostgreSQL, RabbitMQ and Kafka.
sm_stack_restart() {
  set_compose stop strategy-management strategy-management-worker && set_compose stop rabbitmq kafka postgres && sm_wait
}

# unknown-strategy (NC-I3-04): strategy-management created again with DEFAULT_STRATEGY_ID=unknown-strategy and watched;
# facts/unknown-strategy-ready.txt is `ready` if its health check ever reported healthy, `not-ready` otherwise;
# facts/unknown-strategy.log is its log. Afterwards it is created again with the set's configuration and must be ready.
sm_unknown_strategy() {
  local waited=0 verdict=not-ready cid
  (export DEFAULT_STRATEGY_ID="${SM_UNKNOWN_STRATEGY}" && set_compose up -d --no-deps strategy-management) || return 1
  cid="$(set_compose ps -a -q strategy-management)"
  [[ -n "${cid}" ]] || return 1
  while ((waited < SM_NOT_READY_WATCH_S)); do
    [[ "$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{end}}' "${cid}")" == healthy ]] && verdict=ready
    sleep "${SM_PROBE_STEP_S}"
    waited=$((waited + SM_PROBE_STEP_S))
  done
  echo "${verdict}" >"${FACTS}/unknown-strategy-ready.txt"
  docker logs "${cid}" >"${FACTS}/unknown-strategy.log" 2>&1
  set_compose up -d --no-deps --wait --wait-timeout "${SM_WAIT_S}" strategy-management
}

# default-timeframe TIMEFRAME=<timeframe> FACT=<name> (AC-I4-11): strategy-management created again with
# DEFAULT_STRATEGY_TIMEFRAME=<timeframe> (the set's demo strategy, main timeframe M5) and watched as for NC-I3-04;
# facts/<name>-ready.txt is `ready` or `not-ready`, facts/<name>.log its log. Afterwards it is created again with the
# set's configuration and must be ready.
SM_TIMEFRAME_PATTERN='^[A-Z][A-Z0-9]{0,3}$'
SM_FACT_PATTERN='^[a-z0-9-]+$'
sm_default_timeframe() {
  local pair timeframe="" fact="" waited=0 verdict=not-ready cid
  for pair in "$@"; do
    [[ "${pair%%=*}" == TIMEFRAME ]] && timeframe="${pair#*=}"
    [[ "${pair%%=*}" == FACT ]] && fact="${pair#*=}"
  done
  [[ "${timeframe}" =~ ${SM_TIMEFRAME_PATTERN} ]] || { echo "invalid timeframe '${timeframe}'" >&2; return 1; }
  [[ "${fact}" =~ ${SM_FACT_PATTERN} ]] || { echo "invalid fact name '${fact}'" >&2; return 1; }
  (export DEFAULT_STRATEGY_TIMEFRAME="${timeframe}" && set_compose up -d --no-deps strategy-management) || return 1
  cid="$(set_compose ps -a -q strategy-management)"
  [[ -n "${cid}" ]] || return 1
  while ((waited < SM_NOT_READY_WATCH_S)); do
    [[ "$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{end}}' "${cid}")" == healthy ]] && verdict=ready
    sleep "${SM_PROBE_STEP_S}"
    waited=$((waited + SM_PROBE_STEP_S))
  done
  echo "${verdict}" >"${FACTS}/${fact}-ready.txt"
  docker logs "${cid}" >"${FACTS}/${fact}.log" 2>&1
  set_compose up -d --no-deps --wait --wait-timeout "${SM_WAIT_S}" strategy-management
}

# default-strategy [STRATEGY=<id>] (AC-I3-11): strategy-management and its worker created again with
# DEFAULT_STRATEGY_ID=<id>, as the stack is started for each demo strategy (only strategy-management restarts between the
# strategies here; market-data is not part of this set); without STRATEGY with the set's configuration again.
sm_default_strategy() {
  local pair strategy=""
  for pair in "$@"; do [[ "${pair%%=*}" == STRATEGY ]] && strategy="${pair#*=}"; done
  if [[ -z "${strategy}" ]]; then
    sm_wait
    return
  fi
  [[ "${strategy}" =~ ${SM_STRATEGY_PATTERN} ]] || { echo "invalid strategy id '${strategy}'" >&2; return 1; }
  (export DEFAULT_STRATEGY_ID="${strategy}" && sm_wait)
}

# NC-I2-07: the broker of the set stopped and started again (the start waits until it is healthy).
sm_stop_rabbitmq() { set_compose stop rabbitmq; }
sm_start_rabbitmq() { set_compose up -d --no-deps --wait --wait-timeout "${SM_WAIT_S}" rabbitmq; }

declare -A SET_OPS=(
  [restart-set]="sm_stack_restart"
  [unknown-strategy]="sm_unknown_strategy"
  [default-strategy]="sm_default_strategy"
  [default-timeframe]="sm_default_timeframe"
  [stop-rabbitmq]="sm_stop_rabbitmq"
  [start-rabbitmq]="sm_start_rabbitmq"
)
