# Host operations and runner hooks of the system set (the host steps of the iteration 3 orchestrators lib.sh and
# lib-i3.sh, moved here). Sourced by run-set.sh: `set_compose` is the Compose command line of ta-test (no profile),
# COMPOSE the same as one string, ROOT, RUN_DIR, LOGS, FACTS and SECRETS the paths of the run (set by run-set.sh after
# sourcing this file, so they are used only inside functions). The arguments of a request arrive as KEY=VALUE words
# (run-set.sh lets only plain pairs through); every operation takes only the keys it knows.
#
# No container touches the Docker socket (AGENTS.md rule 9): these functions change the stack and collect raw facts into
# ${FACTS}; the checks judge them. `sys_op` records an operation (exit code, start, duration) in facts/ops.jsonl, which
# acceptance/hostfacts.py reads.
#
# The configuration of the stack lives in ${RUN_DIR}/stack.env (KEY=VALUE lines that differ from deploy/.env.example,
# acceptance/stackconfig.py reads it too) and is applied to every Compose and make call, so that no call recreates a
# service with another configuration.

SYS_STACK_KEYS=(MARKET_DATA_MODE MARKET_INSTRUMENT REPLAY_CANDLES_PER_SECOND REPLAY_ON_RESTART REPLAY_START_TIME
  DEFAULT_STRATEGY_ID MARKET_TIMEFRAMES)
SYS_STACK_KEY_PATTERN='^(MARKET_DATA_MODE|MARKET_INSTRUMENT|REPLAY_CANDLES_PER_SECOND|REPLAY_ON_RESTART|REPLAY_START_TIME|DEFAULT_STRATEGY_ID|MARKET_TIMEFRAMES)$'
SYS_WAIT_S=300
SYS_GITLEAKS_IMAGE="zricethezav/gitleaks:v8.30.0"
SYS_POSTGRES_IMAGE="postgres:17.11-alpine"
SYS_REDIS_IMAGE="redis:7.4.12-alpine"
# AC-I1-11: the other generator settings, on an empty candle table of market-data.
SYS_OTHER_GENERATOR=(GENERATOR_CANDLE_INTERVAL_MS=1000 GENERATOR_SEED=7 GENERATOR_HISTORY_CANDLES=100)
# NC-I3-01: an instrument with nothing imported.
SYS_EMPTY_INSTRUMENT=USDJPY
SYS_FIXTURES_NAME=fixtures
# AC-I3-01: the simulated working project, on its own secrets and ports (working port + 20000).
SYS_WORK_PROJECT=ta-work-sim
SYS_WORK_PORT_OFFSET=20000
SYS_TEST_PROJECT_PATTERN='^ta-test(-[a-z0-9]+)*$'
SYS_PROC_LIST='for d in /proc/[0-9]*; do p=${d#/proc/}; if read -r _ _ _ ppid _ < "$d/stat" 2>/dev/null; then printf "%s %s %s\n" "$p" "$ppid" "$(tr "\0" " " < "$d/cmdline" 2>/dev/null)"; fi; done'

# --- helpers -----------------------------------------------------------------------------------------------------------

# sys_op NAME COMMAND...: run a command, record exit code, start and duration in facts/ops.jsonl, keep its output in
# facts/NAME.log; returns the command's exit code.
sys_op() {
  local name="$1" start_ms end_ms code elapsed_ms
  shift
  start_ms="$(date +%s%3N)"
  "$@" >"${FACTS}/${name}.log" 2>&1
  code=$?
  end_ms="$(date +%s%3N)"
  elapsed_ms=$((end_ms - start_ms))
  printf '{"name":"%s","exit_code":%d,"started_epoch_ms":%d,"seconds":%d.%03d}\n' \
    "${name}" "${code}" "${start_ms}" $((elapsed_ms / 1000)) $((elapsed_ms % 1000)) >>"${FACTS}/ops.jsonl"
  echo "$(date -u +%H:%M:%S) ${name}: exit ${code} in $((elapsed_ms / 1000)) s"
  return "${code}"
}

# The stack configuration of stack.env in the current shell (call it in a subshell).
sys_env() {
  local key
  for key in "${SYS_STACK_KEYS[@]}"; do unset "${key}"; done
  [[ -f "${RUN_DIR}/stack.env" ]] || return 0
  set -a
  # shellcheck disable=SC1091
  source "${RUN_DIR}/stack.env"
  set +a
}

# sys_stack_set KEY=VALUE...: change stack.env (an empty value removes the key, so the default of .env.example applies).
sys_stack_set() {
  local pair key
  touch "${RUN_DIR}/stack.env"
  for pair in "$@"; do
    key="${pair%%=*}"
    [[ "${key}" =~ ${SYS_STACK_KEY_PATTERN} ]] || { echo "not a stack setting: ${key}" >&2; return 1; }
    grep -v "^${key}=" "${RUN_DIR}/stack.env" >"${RUN_DIR}/stack.env.new" || true
    [[ -n "${pair#*=}" ]] && echo "${pair}" >>"${RUN_DIR}/stack.env.new"
    mv "${RUN_DIR}/stack.env.new" "${RUN_DIR}/stack.env"
  done
}

# A Makefile target against the test project: its Compose line, the throwaway secrets, no deploy/.env.
sys_make() {
  make -C "${ROOT}" --no-print-directory "PROJECT=${PROJECT}" "COMPOSE=${COMPOSE}" "SECRETS_DIR=${SECRETS}" LOCAL_ENV_FILE= "$@"
}

sys_wait() { WAIT_TIMEOUT_S="${SYS_WAIT_S}" "${ROOT}/deploy/wait-ready.sh"; }
sys_container() {
  docker ps -a -q --filter "label=${PROJECT_LABEL}=${1:-${PROJECT}}" --filter "label=${SERVICE_LABEL}=$2" | head -n1
}

# sys_init_exit_codes FACT PROJECT SERVICE...: the exit codes of one-shot containers as a JSON object.
sys_init_exit_codes() {
  local file="$1" project="$2" out="" service id
  shift 2
  for service in "$@"; do
    id="$(sys_container "${project}" "${service}")"
    out+="${out:+, }\"${service}\": $(docker inspect -f '{{.State.ExitCode}}' "${id}" 2>/dev/null || echo null)"
  done
  echo "{${out}}" >"${FACTS}/${file}"
}

# --- runner hooks ------------------------------------------------------------------------------------------------------

# Before the start: the simulated working project with a marker in every volume (AC-I3-01). (The images that existed
# before the run, AC-I4-02, are listed by run-set.sh before it builds anything.)
set_prepare() {
  sys_work_remove >/dev/null 2>&1
  sys_work_create || return 1
  sys_work_dump work-volumes-before.txt
}

# AC-I2-01: `make clean && make secrets && make up` with the account set (run-set.sh set it), the start events recorded
# live (the daemon keeps only a short history of them and health probes flood it).
set_start() {
  local events_pid code
  sys_op clean sys_make clean
  sys_op secrets-generate sys_make secrets
  docker events --filter type=container --filter "label=${PROJECT_LABEL}=${PROJECT}" --filter event=start \
    --filter event=die --filter event=health_status --format '{{json .}}' >"${FACTS}/up-events.jsonl" &
  events_pid=$!
  sys_op up sys_make up
  code=$?
  sleep 2
  kill "${events_pid}" 2>/dev/null
  wait "${events_pid}" 2>/dev/null
  set_compose ps -a --format json >"${FACTS}/up-ps.json"
  cat "${FACTS}/up.log"
  return "${code}"
}

# After the checks: the test project is stopped (volumes kept) as the owner would, the image names are collected
# (AC-I4-02), the simulated working project starts on its own secrets and is removed, then `make clean-test` removes
# every test project (AC-I3-01). clean-test is not run when a test project of someone else exists (the brief of the
# lead: never remove a ta-test* project one did not start); the check then fails on the missing fact.
set_finish() {
  sys_init_exit_codes test-init-exit.json "${PROJECT}" kafka-init rabbitmq-init
  (sys_env && sys_op down sys_make down)
  list_images >"${FACTS}/images-after.txt"
  sys_image_facts
  sys_work_dump work-volumes-after-test.txt
  sys_op work-up sys_work_up
  sys_init_exit_codes work-up-init-exit.json "${SYS_WORK_PROJECT}" kafka-init
  sys_work_remove >"${LOGS}/work-remove.log" 2>&1
  sys_foreign_test_projects >"${FACTS}/foreign-test-projects.txt"
  if [[ -s "${FACTS}/foreign-test-projects.txt" ]]; then
    echo "make clean-test not run: test projects of others exist: $(tr '\n' ' ' <"${FACTS}/foreign-test-projects.txt")"
    return 0
  fi
  sys_other_objects >"${FACTS}/other-before-clean-test.txt"
  sys_op clean-test make -C "${ROOT}" --no-print-directory clean-test
  sys_other_objects >"${FACTS}/other-after-clean-test.txt"
  sys_test_objects >"${FACTS}/after-clean-test.txt"
  return 0
}

# --- AC-I4-02: image names -----------------------------------------------------------------------------------------------

# The resolved image names of the working project and of the test project (rendering only; the working project is not
# touched), and `make compose-check` on a temporary copy of the Compose file without the `image:` of gateway.
sys_image_facts() {
  local copy="${RUN_DIR}/data/compose-without-gateway-image.yaml"
  docker compose -p trader-assistant --project-directory "${ROOT}/deploy" -f "${ROOT}/deploy/compose.yaml" \
    --env-file "${ROOT}/deploy/.env.example" config --format json >"${FACTS}/config-working.json"
  set_compose config --format json >"${FACTS}/config-test.json"
  awk '/^  [a-z0-9-]+:$/ { service = $1 } !(service == "gateway:" && $1 == "image:")' "${ROOT}/deploy/compose.yaml" >"${copy}"
  sys_op compose-check-without-gateway-image env -u MAKEFLAGS -u MFLAGS -u MAKELEVEL -u COMPOSE -u PROJECT \
    make -C "${ROOT}" --no-print-directory LOCAL_ENV_FILE= \
    "COMPOSE=docker compose -p trader-assistant --project-directory ${ROOT}/deploy -f ${copy} --env-file deploy/.env.example" \
    compose-check
}

# --- AC-I3-01: the simulated working project -----------------------------------------------------------------------------

sys_work_make() {
  local offset="${SYS_WORK_PORT_OFFSET}"
  (
    unset COMPOSE "${SYS_STACK_KEYS[@]}" GENERATOR_CANDLE_INTERVAL_MS
    make -C "${ROOT}" --no-print-directory "PROJECT=${SYS_WORK_PROJECT}" "SECRETS_DIR=$(sys_work_secrets_dir)" \
      LOCAL_ENV_FILE= "WEB_PORT=$((8080 + offset))" "GRAFANA_PORT=$((3000 + offset))" \
      "PROMETHEUS_PORT=$((9090 + offset))" "RABBITMQ_UI_PORT=$((15672 + offset))" "POSTGRES_PORT=$((5432 + offset))" \
      "REDIS_PORT=$((6379 + offset))" "KAFKA_ADMIN_PORT=$((9094 + offset))" "KAFKA_UI_PORT=$((8081 + offset))" \
      "GELF_PORT=$((12201 + offset))" "$@"
  )
}

# The throwaway secrets of the simulated working project: those of a test stack (SECRETS_ROOT is set by run-set.sh).
sys_work_secrets_dir() { echo "${SECRETS_ROOT}/deploy/test/${SYS_WORK_PROJECT}"; }

sys_work_secrets() {
  local password
  local directory
  directory="$(sys_work_secrets_dir)"
  (umask 077 && mkdir -p "${directory}") && chmod 700 "${directory}" || return 1
  password="$(head -c 18 /dev/urandom | base64 | tr -d '/+=\n')"
  sys_work_make secrets && printf '%s\n%s\n%s\n' work "${password}" "${password}" | sys_work_make set-password
}

sys_work_volume_names() {
  docker compose -p "${SYS_WORK_PROJECT}" -f "${ROOT}/deploy/compose.yaml" --env-file "${ROOT}/deploy/.env.example" \
    config --volumes | sed "s/^/${SYS_WORK_PROJECT}_/"
}

# The working project is created the way the owner's was: a first `make up` on its own secrets lets its services
# initialise their volumes (ownership, databases), then it is stopped (volumes kept) and a marker file is added to every
# volume. Volumes made by a root helper alone are unusable for the non-root services (loki cannot write, initdb refuses
# a non-empty directory).
sys_work_create() {
  local name
  (sys_work_secrets && sys_work_make up && sys_work_make down) >"${LOGS}/work-create.log" 2>&1 ||
    { tail -n 20 "${LOGS}/work-create.log"; return 1; }
  for name in $(sys_work_volume_names); do
    docker run --rm -v "${name}:/v" "${SYS_POSTGRES_IMAGE}" sh -c "echo marker-${name} > /v/.marker" || return 1
  done
}

sys_work_dump() {
  local name
  for name in $(docker volume ls -q --filter "label=${PROJECT_LABEL}=${SYS_WORK_PROJECT}" | sort); do
    echo "${name} $(docker run --rm -v "${name}:/v:ro" "${SYS_POSTGRES_IMAGE}" cat /v/.marker 2>&1)"
  done >"${FACTS}/$1"
}

# A later `make up` of the working project with its own secrets (its volumes already hold the marker files).
sys_work_up() { sys_work_secrets && sys_work_make up; }
sys_work_remove() { sys_work_make clean && rm -rf -- "${SECRETS_ROOT:?}/deploy/test/${SYS_WORK_PROJECT:?}"; }

# Containers, volumes and networks that are not test projects: make clean-test must leave them as they are.
sys_other_objects() {
  {
    docker ps -a --format "{{.Label \"${PROJECT_LABEL}\"}} {{.Names}}"
    docker volume ls --format "{{.Label \"${PROJECT_LABEL}\"}} {{.Name}}"
    docker network ls --format "{{.Label \"${PROJECT_LABEL}\"}} {{.Name}}"
  } | grep -v -E '^ta-test(-[a-z0-9]+)* ' | sort
}

sys_test_objects() {
  {
    docker ps -a --format "{{.Label \"${PROJECT_LABEL}\"}}"
    docker volume ls --format "{{.Label \"${PROJECT_LABEL}\"}}"
    docker network ls --format "{{.Label \"${PROJECT_LABEL}\"}}"
  } | grep -E "${SYS_TEST_PROJECT_PATTERN}" | sort -u
}

sys_foreign_test_projects() { sys_test_objects | grep -v -x "${PROJECT}"; }

# --- operations the checks request ---------------------------------------------------------------------------------------

# configure KEY=VALUE...: change the stack configuration and bring the stack to it (only changed services are recreated).
sys_configure() { sys_stack_set "$@" && (sys_env && set_compose up -d && sys_wait); }

sys_stop_service() { (sys_env && set_compose stop "$1"); }
# NC-I2-07: the broker started again; the operation returns as soon as rabbitmq itself is healthy (the moment "the
# broker returns"), not when the whole stack is ready again (stack-wait).
sys_start_broker() { (sys_env && set_compose start rabbitmq && set_compose up -d --no-deps --wait --wait-timeout "${SYS_WAIT_S}" rabbitmq); }
sys_stack_wait() { (sys_env && sys_wait); }
sys_start_service() { (sys_env && set_compose start "$1" && sys_wait); }
# The replay begins again (REPLAY_ON_RESTART); the checks do not wait for readiness.
sys_restart_market_data() { (sys_env && set_compose restart market-data); }
sys_restart_gateway() { (sys_env && set_compose restart gateway && sys_wait); }
# AC-I2-09: `make down && make up` with an active run.
sys_stack_restart() { (sys_env && sys_make down && sys_make up && sys_wait); }

# The run process is the child of the main process of strategy-execution (the resource tracker is not).
sys_kill_run_process() {
  local cid pid pids
  cid="$(set_compose ps -q strategy-execution)"
  docker exec "${cid}" sh -c "${SYS_PROC_LIST}" >"${FACTS}/nc04-procs-before.txt" || return 1
  pids="$(awk 'NF >= 3 && $2 == 1 && $0 !~ /resource_tracker/ { print $1 }' "${FACTS}/nc04-procs-before.txt")"
  [[ -n "${pids}" ]] || return 1
  for pid in ${pids}; do docker exec "${cid}" sh -c "kill -KILL ${pid}" || return 1; done
}

# health FACT=<name>: state, health, start time and restart count of every container of the stack, one JSON object per
# line (facts/<name>.jsonl); NC-I1-05 / NC-I2-04 / NC-I3-07: "other containers stay healthy" after a kill.
sys_health() {
  local pair name="" ids
  for pair in "$@"; do [[ "${pair%%=*}" == FACT ]] && name="${pair#*=}"; done
  [[ "${name}" =~ ^[a-z0-9-]+$ ]] || { echo "invalid FACT '${name}'" >&2; return 1; }
  ids="$(set_compose ps -a -q)"
  [[ -n "${ids}" ]] || return 1
  # shellcheck disable=SC2086
  docker inspect --format \
    "{\"service\":\"{{index .Config.Labels \"${SERVICE_LABEL}\"}}\",\"status\":\"{{.State.Status}}\",\"health\":\"{{if .State.Health}}{{.State.Health.Status}}{{end}}\",\"started_at\":\"{{.State.StartedAt}}\",\"restarts\":{{.RestartCount}}}" \
    ${ids} >"${FACTS}/${name}.jsonl"
}

# AC-I1-11: market-data on an empty candle table with other generator settings (interval 1000 ms, seed 7, 100 history
# candles). The unix socket of PostgreSQL trusts local connections, so the delete runs under the market-data account
# itself (as `make replay-reset`).
sys_other_generator() {
  (
    sys_env
    set_compose stop market-data || return 1
    echo "DELETE FROM candles;" | set_compose exec -T postgres psql -v ON_ERROR_STOP=1 -U market_data -d market_data -f - ||
      return 1
    export "${SYS_OTHER_GENERATOR[@]}"
    set_compose up -d --no-deps market-data && sys_wait
  )
}

# NC-I3-01: `make down`, then `make up` in replay mode for an instrument with nothing imported. The die events of
# market-data are recorded live; the states of the services that depend on it and its log are kept.
sys_nc01_up() {
  local events_pid codes service status services=""
  (sys_env && sys_make down) >"${LOGS}/nc01-down.log" 2>&1
  sys_stack_set MARKET_DATA_MODE=replay "MARKET_INSTRUMENT=${SYS_EMPTY_INSTRUMENT}" || return 1
  docker events --filter "container=${PROJECT}-market-data-1" --filter event=die \
    --format '{{index .Actor.Attributes "exitCode"}}' >"${FACTS}/nc01-die-events.txt" &
  events_pid=$!
  (sys_env && sys_op nc01-up sys_make up)
  sleep 3
  kill "${events_pid}" 2>/dev/null
  wait "${events_pid}" 2>/dev/null
  codes="$(paste -sd, - <"${FACTS}/nc01-die-events.txt")"
  for service in gateway web strategy-execution; do
    status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' \
      "$(sys_container "${PROJECT}" "${service}")" 2>/dev/null || echo absent)"
    services+="${services:+,}\"${service}\":\"${status:-absent}\""
  done
  printf '{"exit_codes": [%s], "services": {%s}}\n' "${codes}" "${services}" >"${FACTS}/nc01-state.json"
  docker logs "$(sys_container "${PROJECT}" market-data)" >"${FACTS}/nc01-market-data.log" 2>&1
  return 0
}

# The fixture files imported (market-data stopped, as the owner stops it before importing); `make import-histdata`.
sys_import_fixtures() {
  (sys_env && set_compose stop market-data) || return 1
  (sys_env && sys_op "import-${SYS_FIXTURES_NAME}" sys_make import-histdata "HISTDATA_DIR=${ROOT}/tests/fixtures/histdata")
}

# inspect SUFFIX=<name>: inspection of every container of the stack, its process lists, the configuration (with the
# acceptance profile, as the iteration 3 suite) and the configuration with the `tools` profile (the import container).
sys_inspect() {
  local suffix="" pair ids id service
  for pair in "$@"; do [[ "${pair%%=*}" == SUFFIX ]] && suffix="${pair#*=}"; done
  [[ "${suffix}" =~ ^[a-z0-9-]*$ ]] || return 1
  ids="$(set_compose ps -a -q)"
  # shellcheck disable=SC2086
  docker inspect ${ids} >"${FACTS}/inspect${suffix:+-${suffix}}.json" || return 1
  for id in ${ids}; do
    service="$(docker inspect -f "{{index .Config.Labels \"${SERVICE_LABEL}\"}}" "${id}")"
    docker top "${id}" -eo uid,pid,comm >"${FACTS}/top-${service}.txt" 2>/dev/null || true
  done
  (sys_env && set_compose --profile acceptance config --format json >"${FACTS}/compose-config.json") || return 1
  (sys_env && set_compose --profile tools config --format json >"${FACTS}/compose-config-tools.json")
}

# AC-I2-14: the secret scan of the working tree (tracked and untracked, not ignored: what a commit would contain), of the
# full history of the checked-out branch (in a clone), and of a planted, random, non-functional secret.
sys_scan_tree() {
  local tree code
  tree="$(mktemp -d)"
  git -C "${ROOT}" ls-files -z --cached --others --exclude-standard | tar -C "${ROOT}" --null -T - -cf - 2>/dev/null |
    tar -C "${tree}" -xf -
  docker run --rm -v "${tree}:/repo:ro" "${SYS_GITLEAKS_IMAGE}" detect --no-git --source /repo --redact --no-banner
  code=$?
  rm -rf "${tree}"
  return ${code}
}

sys_scan_history() {
  local tree code
  tree="$(mktemp -d)"
  git clone -q --no-hardlinks "${ROOT}" "${tree}/repo" || { rm -rf "${tree}"; return 2; }
  docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory \
    -e GIT_CONFIG_VALUE_0='*' -v "${tree}/repo:/repo:ro" "${SYS_GITLEAKS_IMAGE}" detect --source /repo --redact --no-banner
  code=$?
  rm -rf "${tree}"
  return ${code}
}

sys_scan_canary() {
  local tree code
  tree="$(mktemp -d)"
  printf 'api_key = "%s"\naws_secret_access_key = "%s"\n' "$(head -c 24 /dev/urandom | base64 | tr -d '/+=')" \
    "$(head -c 30 /dev/urandom | base64 | tr -d '\n')" >"${tree}/config.txt"
  docker run --rm -v "${tree}:/repo:ro" "${SYS_GITLEAKS_IMAGE}" detect --no-git --source /repo --redact --no-banner
  code=$?
  rm -rf "${tree}"
  return ${code}
}

sys_repository_scans() {
  sys_op secrets sys_scan_tree
  sys_op secrets-history sys_scan_history
  sys_op secrets-canary sys_scan_canary
  return 0
}

# AC-I2-14: market-data's own account opens its database and is refused by the database of strategy-outcomes.
sys_db_isolation() {
  local password output
  password="$(cat "${SECRETS}/db_market_data_password")"
  {
    if set_compose exec -T -e PGPASSWORD="${password}" postgres psql -h 127.0.0.1 -U market_data -d market_data \
      -tAc 'select 1' >/dev/null 2>&1; then
      echo own-database-ok
    fi
    if output="$(set_compose exec -T -e PGPASSWORD="${password}" postgres psql -h 127.0.0.1 -U market_data \
      -d strategy_outcomes -tAc 'select 1' 2>&1)"; then
      echo "strategy_outcomes-connected"
    else
      echo "strategy_outcomes-denied: $(echo "${output}" | tr '\n' ' ')"
    fi
  } >"${FACTS}/db-isolation.log"
}

# make compose-check renders the configuration twice itself (working ports and test ports): it must not inherit the
# test ports or the test project's Compose line.
sys_compose_check() {
  sys_op compose-check env -u MAKEFLAGS -u MFLAGS -u MAKELEVEL -u COMPOSE -u PROJECT -u WEB_PORT -u GRAFANA_PORT \
    -u PROMETHEUS_PORT -u RABBITMQ_UI_PORT -u POSTGRES_PORT -u REDIS_PORT -u KAFKA_ADMIN_PORT -u KAFKA_UI_PORT -u GELF_PORT \
    make -C "${ROOT}" --no-print-directory LOCAL_ENV_FILE= compose-check
  return 0
}

sys_contracts() { sys_op contracts make -C "${ROOT}" --no-print-directory contracts; return 0; }

# AC-I2-19: the optional admin tools, the administrator clients of PostgreSQL and Redis through the published loopback
# ports (one short container per client image), and `make admin-info`.
sys_admin_tools_up() { (sys_env && sys_op admin-tools-up sys_make admin-tools-up); }
sys_admin_tools_down() { (sys_env && sys_op admin-tools-down sys_make admin-tools-down); }
sys_admin_info() { sys_op admin-info sys_make admin-info; return 0; }

sys_host_client() {
  docker run --rm -i --network host --user "$(id -u):$(id -g)" -e POSTGRES_PORT -e REDIS_PORT "$@"
}

sys_admin_clients() {
  local pg_password redis_password
  pg_password="$(cat "${SECRETS}/postgres_admin_password")"
  redis_password="$(cat "${SECRETS}/redis_admin_password")"
  sys_host_client -e PGPASSWORD="${pg_password}" "${SYS_POSTGRES_IMAGE}" sh -c '
    psql -h 127.0.0.1 -p "${POSTGRES_PORT}" -U admin -d postgres -tAc "select datname from pg_database" 2>&1
    PGPASSWORD= psql -w -h 127.0.0.1 -p "${POSTGRES_PORT}" -U admin -d postgres -tAc "select 1" >/dev/null 2>&1 || echo refused-without-password
    PGPASSWORD=wrong-password psql -w -h 127.0.0.1 -p "${POSTGRES_PORT}" -U admin -d postgres -tAc "select 1" >/dev/null 2>&1 || echo refused-with-wrong-password
  ' >"${FACTS}/admin-postgres.txt" 2>&1
  sys_host_client -e REDISCLI_AUTH="${redis_password}" "${SYS_REDIS_IMAGE}" sh -c '
    redis-cli -h 127.0.0.1 -p "${REDIS_PORT}" --user admin --no-auth-warning ping 2>&1
    redis-cli -h 127.0.0.1 -p "${REDIS_PORT}" --user admin --no-auth-warning --scan >/dev/null 2>&1 && echo scan-ok
    unset REDISCLI_AUTH
    [ "$(redis-cli -h 127.0.0.1 -p "${REDIS_PORT}" --user admin ping 2>&1)" != PONG ] && echo refused-without-password
    [ "$(redis-cli -h 127.0.0.1 -p "${REDIS_PORT}" --user admin --pass wrong-password --no-auth-warning ping 2>&1)" != PONG ] && echo refused-with-wrong-password
  ' >"${FACTS}/admin-redis.txt" 2>&1
  return 0
}

declare -A SET_OPS=(
  [configure]="sys_configure"
  [market-data-restart]="sys_restart_market_data"
  [market-data-stop]="sys_stop_service market-data"
  [market-data-start]="sys_start_service market-data"
  [gateway-stop]="sys_stop_service gateway"
  [gateway-start]="sys_start_service gateway"
  [gateway-restart]="sys_restart_gateway"
  [worker-stop]="sys_stop_service strategy-outcomes-worker"
  [worker-start]="sys_start_service strategy-outcomes-worker"
  [rabbitmq-stop]="sys_stop_service rabbitmq"
  [rabbitmq-start]="sys_start_broker"
  [stack-wait]="sys_stack_wait"
  [kill-run-process]="sys_kill_run_process"
  [health]="sys_health"
  [stack-restart]="sys_stack_restart"
  [other-generator]="sys_other_generator"
  [nc01-up]="sys_nc01_up"
  [import-fixtures]="sys_import_fixtures"
  [inspect]="sys_inspect"
  [repository-scans]="sys_repository_scans"
  [db-isolation]="sys_db_isolation"
  [compose-check]="sys_compose_check"
  [contracts]="sys_contracts"
  [admin-tools-up]="sys_admin_tools_up"
  [admin-tools-down]="sys_admin_tools_down"
  [admin-info]="sys_admin_info"
  [admin-clients]="sys_admin_clients"
)
