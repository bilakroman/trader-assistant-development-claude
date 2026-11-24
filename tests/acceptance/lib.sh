#!/usr/bin/env bash
# Common functions of the host-side orchestrators run-fast.sh (`make acceptance`) and run-regression.sh
# (`make acceptance-regression`); sourced, never run.
#
# No container may touch the Docker socket (AGENTS.md rule 9), so this script performs every operation on the
# stack and collects raw facts into tests/acceptance/.run. Every assertion lives in the acceptance containers
# (pytest), which have no Docker access. A check that needs the host to act while it observes the page leaves a
# request file (tests/acceptance/acceptance/bridge.py); the bridge server below performs the named operation.
#
# The test stack runs on throwaway secrets and a throwaway account in tests/acceptance/.run: the owner's
# deploy/secrets is never read (compose.acceptance.yaml points the compose secrets at the throwaway files).
# Environment: COMPOSE (docker compose command line, exported by the Makefile), PROJECT (default trader-assistant),
# ACCEPTANCE_MEASURE_AGE_S (age of the run before `make measure`, default 600).
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT}"
: "${COMPOSE:?COMPOSE must hold the docker compose command line (run through make acceptance)}"
PROJECT="${PROJECT:-trader-assistant}"
# The single guard of docs/design-i3.md, rule 2: a test run never uses the working project or deploy/secrets.
"${ROOT}/tools/stack/guard.sh" "${PROJECT}" "${ROOT}/tests/acceptance/.run/secrets" || exit 2
RUN_DIR="${ROOT}/tests/acceptance/.run"
FACTS="${RUN_DIR}/facts"
LOGS="${RUN_DIR}/logs"
SECRETS="${RUN_DIR}/secrets"
ACCOUNT="${RUN_DIR}/account"
MEASURE_AGE_S="${ACCEPTANCE_MEASURE_AGE_S:-600}"
GITLEAKS_IMAGE="zricethezav/gitleaks:v8.30.0"
POSTGRES_IMAGE="postgres:17.11-alpine"
REDIS_IMAGE="redis:7.4.12-alpine"
PYTEST_TIMEOUT_S=2400
ACCOUNT_NAME=acceptance
RESTART_ENV=(GENERATOR_CANDLE_INTERVAL_MS=1000 GENERATOR_SEED=7 GENERATOR_HISTORY_CANDLES=100)
PROC_LIST='for d in /proc/[0-9]*; do p=${d#/proc/}; if read -r _ _ _ ppid _ < "$d/stat" 2>/dev/null; then printf "%s %s %s\n" "$p" "$ppid" "$(tr "\0" " " < "$d/cmdline" 2>/dev/null)"; fi; done'

# The checks run against the default configuration of docs/design.md, whatever the calling shell exports.
unset KAFKA_BOOTSTRAP LOG_LEVEL GENERATOR_INSTRUMENT GENERATOR_SEED GENERATOR_START_TIME GENERATOR_CANDLE_INTERVAL_MS \
  GENERATOR_UPDATES_PER_CANDLE GENERATOR_HISTORY_CANDLES HISTORY_CAPACITY STRATEGY_ID STRATEGY_INSTRUMENT \
  STRATEGY_TIMEFRAME MARKET_DATA_URL WS_OUT_BUFFER SESSION_IDLE_TIMEOUT_SECONDS
FIXTURES="${ROOT}/tests/fixtures/histdata"
STACK_ENV="${RUN_DIR}/stack.env"
ACCEPTANCE_USER="$(id -u):$(id -g)"
export ACCEPTANCE_USER FIXTURES
export ACCEPTANCE_PUBLISHED_PORTS="web=${WEB_PORT:-8080},grafana=${GRAFANA_PORT:-3000},alloy=${GELF_PORT:-12201},rabbitmq=${RABBITMQ_UI_PORT:-15672},prometheus=${PROMETHEUS_PORT:-9090},postgres=${POSTGRES_PORT:-5432},redis=${REDIS_PORT:-6379},kafka=${KAFKA_ADMIN_PORT:-9094}"
export ACCEPTANCE_SECRETS_DIR="${SECRETS}"
# ACCEPTANCE_COMPOSE_OVERRIDE (optional): one more Compose file, for checking the suite against a candidate fix of a service.
COMPOSE="${COMPOSE} -f ${ROOT}/tests/acceptance/compose.acceptance.yaml${ACCEPTANCE_COMPOSE_OVERRIDE:+ -f ${ACCEPTANCE_COMPOSE_OVERRIDE}}"
export COMPOSE

STACK_CONFIG_KEYS=(MARKET_DATA_MODE MARKET_INSTRUMENT REPLAY_CANDLES_PER_SECOND REPLAY_ON_RESTART REPLAY_START_TIME DEFAULT_STRATEGY_ID MARKET_TIMEFRAMES)

# The configuration of the stack lives in a file, because the orchestrator and the bridge server are different processes.
apply_stack_env() {
  local key
  for key in "${STACK_CONFIG_KEYS[@]}"; do unset "${key}"; done
  if [[ -f "${STACK_ENV}" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "${STACK_ENV}"
    set +a
  fi
}

# stack_set KEY=VALUE...: change the configuration (an empty value removes the key, so the default of .env.example applies).
stack_set() {
  local pair key
  touch "${STACK_ENV}"
  for pair in "$@"; do
    key="${pair%%=*}"
    grep -v "^${key}=" "${STACK_ENV}" >"${STACK_ENV}.new" || true
    [[ -n "${pair#*=}" ]] && echo "${pair}" >>"${STACK_ENV}.new"
    mv "${STACK_ENV}.new" "${STACK_ENV}"
  done
  apply_stack_env
}

say() { echo "[acceptance] $*"; }

# op NAME COMMAND...: run a command, record exit code, start time and duration in ops.jsonl, keep its output.
op() {
  local name="$1" start_ms end_ms code elapsed_ms
  shift
  say "${name}"
  start_ms="$(date +%s%3N)"
  "$@" >"${FACTS}/${name}.log" 2>&1
  code=$?
  end_ms="$(date +%s%3N)"
  elapsed_ms=$((end_ms - start_ms))
  printf '{"name":"%s","exit_code":%d,"started_epoch_ms":%d,"seconds":%d.%03d}\n' \
    "${name}" "${code}" "${start_ms}" $((elapsed_ms / 1000)) $((elapsed_ms % 1000)) >>"${FACTS}/ops.jsonl"
  say "${name}: exit ${code} in $((elapsed_ms / 1000)) s"
}

# The test stack's make calls use the throwaway secrets directory and the compose command line with the override.
make_target() { make -C "${ROOT}" --no-print-directory "COMPOSE=${COMPOSE}" "SECRETS_DIR=tests/acceptance/.run/secrets" "$@"; }
stack_restart() { make_target down && make_target up; }
stack_wait_ready() { WAIT_TIMEOUT_S=180 "${ROOT}/deploy/wait-ready.sh"; }
in_container() { ${COMPOSE} --profile acceptance run --rm --no-deps -T acceptance "$@"; }
in_host_network() { ${COMPOSE} --profile acceptance run --rm --no-deps -T acceptance-host "$@"; }
container_of() { docker ps --filter "label=com.docker.compose.project=${PROJECT}" --filter "label=com.docker.compose.service=$1" --format '{{.Names}}' | head -n1; }

# run_checks NAME ID...: one pytest session (one worker) for the named checks in the acceptance container.
# CHECK_ENV (an array of `-e NAME=value` pairs) is passed to the test container.
CHECK_ENV=()
run_checks() {
  local name="$1" expression="" id
  shift
  for id in "$@"; do expression+="${expression:+ or }${id}"; done
  run_expression "${name}" "${expression}"
}

# run_expression NAME EXPRESSION: one pytest session for the tests selected by a -k expression.
run_expression() {
  say "checks $1: $2"
  timeout "${PYTEST_TIMEOUT_S}" ${COMPOSE} --profile acceptance run --rm --no-deps -T "${CHECK_ENV[@]}" acceptance pytest -k "$2" >"${LOGS}/pytest-$1.log" 2>&1
  tail -n 2 "${LOGS}/pytest-$1.log"
}

# run_host_checks NAME ID...: the same on the host network, for checks that reach 127.0.0.1 ports.
run_host_checks() {
  local name="$1" expression="" id
  shift
  for id in "$@"; do expression+="${expression:+ or }${id}"; done
  say "host-network checks ${name}: $*"
  timeout "${PYTEST_TIMEOUT_S}" ${COMPOSE} --profile acceptance run --rm --no-deps -T acceptance-host pytest -k "${expression}" >"${LOGS}/pytest-${name}.log" 2>&1
  tail -n 2 "${LOGS}/pytest-${name}.log"
}

run_stage() {
  say "stage $1"
  in_container python -m acceptance.stages "$1" >"${LOGS}/stage-$1.log" 2>&1 || {
    say "stage $1 failed:"
    tail -n 5 "${LOGS}/stage-$1.log"
  }
}

collect_inspection() { # $1 = suffix of the inspect file
  local ids id service
  ids="$(${COMPOSE} ps -a -q)"
  # shellcheck disable=SC2086
  docker inspect ${ids} >"${FACTS}/inspect$1.json" || return 1
  for id in ${ids}; do
    service="$(docker inspect -f '{{index .Config.Labels "com.docker.compose.service"}}' "${id}")"
    docker top "${id}" -eo uid,pid,comm >"${FACTS}/top-${service}.txt" 2>/dev/null || true
  done
  ${COMPOSE} --profile acceptance config --format json >"${FACTS}/compose-config.json"
}

# Tracked files plus untracked files that are not ignored: exactly what a commit would contain.
scan_secrets() {
  local tree code
  tree="$(mktemp -d)"
  git -C "${ROOT}" ls-files -z --cached --others --exclude-standard | tar -C "${ROOT}" --null -T - -cf - 2>/dev/null |
    tar -C "${tree}" -xf -
  docker run --rm -v "${tree}:/repo:ro" "${GITLEAKS_IMAGE}" detect --no-git --source /repo --redact --no-banner
  code=$?
  rm -rf "${tree}"
  return ${code}
}

# The full history of the checked-out branch, scanned in a clone (a worktree's .git is not usable in a container).
scan_history() {
  local tree code
  tree="$(mktemp -d)"
  git clone -q --no-hardlinks "${ROOT}" "${tree}/repo" || { rm -rf "${tree}"; return 2; }
  docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory \
    -e GIT_CONFIG_VALUE_0='*' -v "${tree}/repo:/repo:ro" "${GITLEAKS_IMAGE}" detect --source /repo --redact --no-banner
  code=$?
  rm -rf "${tree}"
  return ${code}
}

# A planted, random, non-functional secret proves that the scanner can find something at all.
scan_canary() {
  local tree code
  tree="$(mktemp -d)"
  printf 'api_key = "%s"\naws_secret_access_key = "%s"\n' "$(head -c 24 /dev/urandom | base64 | tr -d '/+=')" \
    "$(head -c 30 /dev/urandom | base64 | tr -d '\n')" >"${tree}/config.txt"
  docker run --rm -v "${tree}:/repo:ro" "${GITLEAKS_IMAGE}" detect --no-git --source /repo --redact --no-banner
  code=$?
  rm -rf "${tree}"
  return ${code}
}

# AC-I2-14: market-data's own account opens its database and is refused by the database of strategy-outcomes.
db_isolation() {
  local postgres password output
  postgres="$(container_of postgres)"
  password="$(cat "${SECRETS}/db_market_data_password")"
  if docker exec -e PGPASSWORD="${password}" "${postgres}" psql -h 127.0.0.1 -U market_data -d market_data -tAc 'select 1' >/dev/null 2>&1; then
    echo own-database-ok
  fi
  if output="$(docker exec -e PGPASSWORD="${password}" "${postgres}" psql -h 127.0.0.1 -U market_data -d strategy_outcomes -tAc 'select 1' 2>&1)"; then
    echo "strategy_outcomes-connected"
  else
    echo "strategy_outcomes-denied: $(echo "${output}" | tr '\n' ' ')"
  fi
}

host_client() { docker run --rm -i --network host --user "$(id -u):$(id -g)" -e POSTGRES_PORT -e REDIS_PORT "$@"; }

# AC-I2-19: PostgreSQL and Redis through the published loopback ports, with and without the right password.
# One short container per client image (two in total), each running all of its probes.
admin_clients() {
  local pg_password redis_password
  pg_password="$(cat "${SECRETS}/postgres_admin_password")"
  redis_password="$(cat "${SECRETS}/redis_admin_password")"
  host_client -e PGPASSWORD="${pg_password}" "${POSTGRES_IMAGE}" sh -c '
    psql -h 127.0.0.1 -p "${POSTGRES_PORT:-5432}" -U admin -d postgres -tAc "select datname from pg_database" 2>&1
    PGPASSWORD= psql -w -h 127.0.0.1 -p "${POSTGRES_PORT:-5432}" -U admin -d postgres -tAc "select 1" >/dev/null 2>&1 || echo refused-without-password
    PGPASSWORD=wrong-password psql -w -h 127.0.0.1 -p "${POSTGRES_PORT:-5432}" -U admin -d postgres -tAc "select 1" >/dev/null 2>&1 || echo refused-with-wrong-password
  ' >"${FACTS}/admin-postgres.txt" 2>&1
  host_client -e REDISCLI_AUTH="${redis_password}" "${REDIS_IMAGE}" sh -c '
    redis-cli -h 127.0.0.1 -p "${REDIS_PORT:-6379}" --user admin --no-auth-warning ping 2>&1
    redis-cli -h 127.0.0.1 -p "${REDIS_PORT:-6379}" --user admin --no-auth-warning --scan >/dev/null 2>&1 && echo scan-ok
    unset REDISCLI_AUTH
    [ "$(redis-cli -h 127.0.0.1 -p "${REDIS_PORT:-6379}" --user admin ping 2>&1)" != PONG ] && echo refused-without-password
    [ "$(redis-cli -h 127.0.0.1 -p "${REDIS_PORT:-6379}" --user admin --pass wrong-password --no-auth-warning ping 2>&1)" != PONG ] && echo refused-with-wrong-password
  ' >"${FACTS}/admin-redis.txt" 2>&1
}

wait_for_run_age() { # $1 = epoch second at which the run was seen running
  local age
  while age=$(($(date +%s) - $1)); ((age < MEASURE_AGE_S)); do
    sleep 5
  done
  echo "run_age_s=${age} min_age_s=${MEASURE_AGE_S}" >"${FACTS}/run-age-at-measure.txt"
}

measure_stack() { make_target measure | tee "${FACTS}/measure.md"; }

# The run process is the child of the main process of strategy-execution (the resource tracker is not).
kill_run_process() {
  local cid pid pids
  cid="$(${COMPOSE} ps -q strategy-execution)"
  docker exec "${cid}" sh -c "${PROC_LIST}" >"${FACTS}/nc04-procs-before.txt" || return 1
  pids="$(awk 'NF >= 3 && $2 == 1 && $0 !~ /resource_tracker/ { print $1 }' "${FACTS}/nc04-procs-before.txt")"
  [[ -n "${pids}" ]] || return 1
  for pid in ${pids}; do docker exec "${cid}" sh -c "kill -KILL ${pid}" || return 1; done
}

# --- operations a running check may request (bridge) -----------------------------------------------------------
gateway_with() { (export "$1"; ${COMPOSE} up -d gateway) && stack_wait_ready; }
gateway_default() { ${COMPOSE} up -d gateway && stack_wait_ready; }
stop_service() { ${COMPOSE} stop "$1"; }
start_service() { ${COMPOSE} start "$1" && stack_wait_ready; }

declare -A BRIDGE_OPS=(
  [market-data-restart]="restart_market_data"
  [replay-reset]="replay_reset"
  [gateway-stop]="stop_service gateway"
  [gateway-start]="start_service gateway"
  [idle60-set]="gateway_with SESSION_IDLE_TIMEOUT_SECONDS=60"
  [idle60-restore]="gateway_default"
  [ac10-restart-gateway]="restart_gateway"
  [ac10-small-buffer]="gateway_with WS_OUT_BUFFER=5"
  [ac10-default-buffer]="gateway_default"
  [ac11-stop-market-data]="stop_service market-data"
  [ac11-start-market-data]="start_service market-data"
  [ac21-stop-outcomes]="stop_service strategy-outcomes"
  [ac21-start-outcomes]="start_service strategy-outcomes"
  [ac21-stop-market-data]="stop_service market-data"
  [ac21-start-market-data]="start_service market-data"
  [nc04-kill]="kill_run_process"
  [nc05-stop-worker]="stop_service strategy-outcomes-worker"
  [nc05-start-worker]="start_service strategy-outcomes-worker"
  [nc07-stop-rabbitmq]="stop_service rabbitmq"
  [nc07-start-rabbitmq]="start_service rabbitmq"
  [ac09-restart]="stack_restart_and_wait"
)
restart_market_data() { apply_stack_env; ${COMPOSE} restart market-data; }
replay_reset() { apply_stack_env; ${COMPOSE} stop market-data && make_target replay-reset && ${COMPOSE} start market-data; }
restart_gateway() { ${COMPOSE} restart gateway && stack_wait_ready; }
stack_restart_and_wait() { stack_restart && stack_wait_ready; }

bridge_server() {
  local request name
  while [[ ! -e "${RUN_DIR}/bridge.stop" ]]; do
    for request in "${RUN_DIR}"/bridge/*.request; do
      [[ -e "${request}" ]] || continue
      name="$(basename "${request}" .request)"
      rm -f "${request}"
      if [[ -n "${BRIDGE_OPS[${name}]:-}" ]]; then
        # shellcheck disable=SC2086
        op "${name}" ${BRIDGE_OPS[${name}]}
      else
        say "unknown bridge request ${name}"
      fi
      touch "${RUN_DIR}/bridge/${name}.done"
    done
    sleep 0.5
  done
}

clean_up() { make_target clean && make_target up; }

# ---------------------------------------------------------------------------------------------------------------

