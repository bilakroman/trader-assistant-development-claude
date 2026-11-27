# Host operations the checks of the strategy-management set may request through the bridge (acceptance/bridge.py).
# Sourced by run-set.sh: `set_compose` is the Compose command line of the set's project; FACTS is the facts directory of
# the run (set by run-set.sh after sourcing this file). None of these operations takes arguments.

SM_WAIT_S=180
# NC-I3-04: how long strategy-management is watched for readiness with an unknown strategy id, and how often (the
# iteration 3 suite watched 40 s in steps of 5 s; the health check of the service probes every 2 s while starting).
SM_NOT_READY_WATCH_S=40
SM_PROBE_STEP_S=5
SM_UNKNOWN_STRATEGY=unknown-strategy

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

declare -A SET_OPS=(
  [restart-set]="sm_stack_restart"
  [unknown-strategy]="sm_unknown_strategy"
)
