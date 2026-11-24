#!/usr/bin/env bash
# Functions of the iteration 3 orchestrator (run-fast.sh): configuration of the replay stack, import runs, database facts,
# start-up failures and the simulated working project of AC-I3-01. Sourced after lib.sh, never run.

WORK_PROJECT="ta-work-sim"
WORK_PORT_OFFSET=20000
WORK_SECRETS="${RUN_DIR}/work-secrets"
LABEL_PROJECT="com.docker.compose.project"
LABEL_SERVICE="com.docker.compose.service"
MARKET_DATA_PSQL=(psql -h 127.0.0.1 -U market_data -d market_data -At -F'|')

# make compose-check renders the configuration twice itself (working ports and test ports): it must not inherit the test ports.
compose_check_defaults() {
  env -u MAKEFLAGS -u MFLAGS -u MAKELEVEL -u COMPOSE -u PROJECT -u WEB_PORT -u GRAFANA_PORT -u PROMETHEUS_PORT -u RABBITMQ_UI_PORT \
    -u POSTGRES_PORT -u REDIS_PORT -u KAFKA_ADMIN_PORT -u KAFKA_UI_PORT -u GELF_PORT \
    make -C "${ROOT}" --no-print-directory LOCAL_ENV_FILE= compose-check
}

# The facts of the replay stack: inspection of every container, and the configuration with the `tools` profile (the import container).
inspect_replay_stack() {
  collect_inspection "-replay" && ${COMPOSE} --profile tools config --format json >"${FACTS}/compose-config-tools.json"
}

# configure KEY=VALUE...: change the stack configuration and bring the stack to it (only changed services are recreated).
configure() {
  stack_set "$@"
  say "configure $*"
  ${COMPOSE} up -d >"${LOGS}/configure.log" 2>&1 && stack_wait_ready >>"${LOGS}/configure.log" 2>&1 || {
    say "configure failed:"
    tail -n 8 "${LOGS}/configure.log"
    return 1
  }
}

container_id() { docker ps -a -q --filter "label=${LABEL_PROJECT}=${PROJECT}" --filter "label=${LABEL_SERVICE}=$1" | head -n1; }

psql_market() {
  local password
  password="$(cat "${SECRETS}/db_market_data_password")"
  docker exec -e PGPASSWORD="${password}" "$(container_of postgres)" "${MARKET_DATA_PSQL[@]}" "$@"
}

# db_dump NAME: row counts and checksums of imported_candles per instrument, and the rows of import_files.
db_dump() {
  psql_market \
    -c "select 'rows', instrument, count(*) from imported_candles group by instrument order by instrument" \
    -c "select 'checksum', instrument, md5(string_agg(open_time::text || '/' || open::text || '/' || high::text || '/' || low::text || '/' || close::text, ',' order by open_time)) from imported_candles group by instrument order by instrument" \
    -c "select 'file', file_name, size_bytes, sha256, rows, first_time, last_time from import_files order by file_name" \
    >"${FACTS}/$1.txt" 2>&1
}

import_histdata() {
  local dir="$1"
  shift
  apply_stack_env
  make_target import-histdata "HISTDATA_DIR=${dir}" "$@"
}

import_containers() { docker ps -a -q --filter "label=${LABEL_PROJECT}=${PROJECT}" --filter "label=${LABEL_SERVICE}=market-data-import" | wc -l >"${FACTS}/imp-containers.txt"; }

# The import scenario of AC-I3-02 and AC-I3-03; market-data is stopped, as the owner stops the stack before importing.
import_scenario() {
  local copy="${RUN_DIR}/data/fixture-copy" invalid="${RUN_DIR}/data/invalid-run"
  op imp-run1 import_histdata "${FIXTURES}"
  db_dump db-run1
  op imp-run2 import_histdata "${FIXTURES}"
  db_dump db-run2
  run_stage copy-fixture
  op imp-run3 import_histdata "${copy}"
  db_dump db-run3
  psql_market -c "select 'row', close from imported_candles where instrument = 'EURUSD' and open_time = '$(cat "${RUN_DIR}/data/fixture-copy-time.txt")'" >"${FACTS}/db-run3-row.txt" 2>&1
  op imp-replace import_histdata "${FIXTURES}" "IMPORT_ARGS=--replace"
  db_dump db-replace
  mkdir -p "${invalid}"
  cp "${FIXTURES}/invalid/"*_M1_utc.csv "${FIXTURES}/GBPUSD_M1_utc.csv" "${invalid}/"
  op imp-invalid import_histdata "${invalid}"
  db_dump db-invalid
  op imp-unset import_histdata ""
  op imp-notdir import_histdata "/nonexistent-histdata-directory"
  import_containers
}

# Failures at start (NC-I3-01, 03, 04); each leaves the stack as it was.
nc01_scenario() {
  # market-data of the previous scenario may still be replaying: the mark is taken when it publishes nothing more.
  ${COMPOSE} stop market-data >/dev/null 2>&1
  run_stage topic-mark
  make_target down >"${LOGS}/nc01-down.log" 2>&1
  stack_set MARKET_INSTRUMENT=USDJPY
  local codes cid services="" service status events_pid
  # The die events are recorded live while `make up` runs: the daemon keeps only a short history of them.
  docker events --filter "container=${PROJECT}-market-data-1" --filter event=die --format '{{.Actor.Attributes.exitCode}}' \
    >"${FACTS}/nc01-die-events.txt" &
  events_pid=$!
  op nc01-up make_target up
  sleep 3
  kill "${events_pid}" 2>/dev/null
  cid="$(container_id market-data)"
  codes="$(paste -sd, - <"${FACTS}/nc01-die-events.txt")"
  for service in gateway web strategy-execution; do
    status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$(container_id "${service}")" 2>/dev/null || echo absent)"
    services+="${services:+,}\"${service}\":\"${status:-absent}\""
  done
  printf '{"exit_codes": [%s], "services": {%s}}\n' "${codes}" "${services}" >"${FACTS}/nc01-state.json"
  docker logs "${cid}" >"${FACTS}/nc01-market-data.log" 2>&1
  configure MARKET_INSTRUMENT=
}

nc03_run() { # VARIABLE VALUE
  apply_stack_env
  timeout 90 ${COMPOSE} run --rm --no-deps -T -e "$1=$2" market-data
}

nc04_scenario() {
  local waited=0 verdict="not-ready" cid
  apply_stack_env
  (export DEFAULT_STRATEGY_ID=unknown-strategy; ${COMPOSE} up -d --no-deps strategy-management >"${FACTS}/nc04-up.log" 2>&1)
  cid="$(container_id strategy-management)"
  while ((waited < 40)); do
    [[ "$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{end}}' "${cid}")" == healthy ]] && verdict="ready"
    sleep 5
    waited=$((waited + 5))
  done
  echo "${verdict}" >"${FACTS}/nc04-ready.txt"
  docker logs "${cid}" >"${FACTS}/nc04-strategy-management.log" 2>&1
  apply_stack_env
  ${COMPOSE} up -d --no-deps strategy-management >/dev/null 2>&1
  stack_wait_ready >/dev/null 2>&1
}

# --- AC-I3-01: a simulated working project ------------------------------------------------------------------------------
work_volume_names() {
  docker compose -p "${WORK_PROJECT}" -f "${ROOT}/deploy/compose.yaml" --env-file "${ROOT}/deploy/.env.example" config --volumes | sed "s/^/${WORK_PROJECT}_/"
}

# The working project is created the way the owner's was: a first `make up` on its own secrets lets its services initialise
# their volumes (ownership, databases), then it is stopped (volumes kept) and a marker file is added to every volume. Volumes
# made by a root helper alone are unusable for the non-root services (loki cannot write, initdb refuses a non-empty directory).
work_create() {
  local name password
  mkdir -p "${WORK_SECRETS}"
  chmod 700 "${WORK_SECRETS}"
  password="$(head -c 18 /dev/urandom | base64 | tr -d '/+=\n')"
  (
    unset "${STACK_CONFIG_KEYS[@]}"
    work_make secrets && printf '%s\n%s\n%s\n' work "${password}" "${password}" | work_make set-password && work_make up && work_make down
  ) >"${LOGS}/work-create.log" 2>&1 || { tail -n 20 "${LOGS}/work-create.log"; return 1; }
  for name in $(work_volume_names); do
    docker run --rm -v "${name}:/v" "${POSTGRES_IMAGE}" sh -c "echo marker-${name} > /v/.marker"
  done
}

work_dump() { # $1 = fact file
  local name
  {
    for name in $(docker volume ls -q --filter "label=${LABEL_PROJECT}=${WORK_PROJECT}" | sort); do
      echo "${name} $(docker run --rm -v "${name}:/v:ro" "${POSTGRES_IMAGE}" cat /v/.marker 2>&1)"
    done
  } >"${FACTS}/$1"
}

init_exit_codes() { # FACT_FILE PROJECT SERVICE...: the exit codes of one-shot containers as a JSON object
  local file="$1" project="$2" out="" service id
  shift 2
  for service in "$@"; do
    id="$(docker ps -a -q --filter "label=${LABEL_PROJECT}=${project}" --filter "label=${LABEL_SERVICE}=${service}" | head -n1)"
    out+="${out:+, }\"${service}\": $(docker inspect -f '{{.State.ExitCode}}' "${id}")"
  done
  echo "{${out}}" >"${FACTS}/${file}"
}

work_make() {
  make -C "${ROOT}" --no-print-directory "PROJECT=${WORK_PROJECT}" "SECRETS_DIR=${WORK_SECRETS}" LOCAL_ENV_FILE= \
    "WEB_PORT=$((8080 + WORK_PORT_OFFSET))" "GRAFANA_PORT=$((3000 + WORK_PORT_OFFSET))" "PROMETHEUS_PORT=$((9090 + WORK_PORT_OFFSET))" \
    "RABBITMQ_UI_PORT=$((15672 + WORK_PORT_OFFSET))" "POSTGRES_PORT=$((5432 + WORK_PORT_OFFSET))" "REDIS_PORT=$((6379 + WORK_PORT_OFFSET))" \
    "KAFKA_ADMIN_PORT=$((9094 + WORK_PORT_OFFSET))" "KAFKA_UI_PORT=$((8081 + WORK_PORT_OFFSET))" "GELF_PORT=$((12201 + WORK_PORT_OFFSET))" "$@"
}

# make up of the simulated working project on its own secrets: its volumes already hold the marker files.
work_up() {
  mkdir -p "${WORK_SECRETS}"
  chmod 700 "${WORK_SECRETS}"
  local password
  password="$(head -c 18 /dev/urandom | base64 | tr -d '/+=\n')"
  (
    unset COMPOSE "${STACK_CONFIG_KEYS[@]}"
    work_make secrets && printf '%s\n%s\n%s\n' work "${password}" "${password}" | work_make set-password && work_make up
  )
}

work_down() { (unset COMPOSE; work_make down); }
work_remove() { (unset COMPOSE; work_make clean); }

# The Compose projects, volumes and networks that are not test projects: make clean-test must leave them as they are.
other_objects() {
  {
    docker ps -a --format "{{.Label \"${LABEL_PROJECT}\"}} {{.Names}}"
    docker volume ls --format "{{.Label \"${LABEL_PROJECT}\"}} {{.Name}}"
    docker network ls --format "{{.Label \"${LABEL_PROJECT}\"}} {{.Name}}"
  } | grep -v -E '^ta-test(-[A-Za-z0-9]+)? ' | sort
}

test_objects() {
  {
    docker ps -a --format "{{.Label \"${LABEL_PROJECT}\"}}"
    docker volume ls --format "{{.Label \"${LABEL_PROJECT}\"}}"
    docker network ls --format "{{.Label \"${LABEL_PROJECT}\"}}"
  } | grep -E '^ta-test(-[A-Za-z0-9]+)?$' | sort -u
}
