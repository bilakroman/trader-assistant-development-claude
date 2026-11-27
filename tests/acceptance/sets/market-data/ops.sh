# Host operations the checks of the market-data set may request through the bridge (acceptance/bridge.py).
# Sourced by run-set.sh: `set_compose` is the Compose command line of the set's project, COMPOSE the same as one string,
# ROOT, RUN_DIR, FACTS and SECRETS the paths of the run. The arguments of a request arrive as KEY=VALUE words (run-set.sh
# lets only plain pairs through); every operation takes only the keys it knows.
#
# The configuration of market-data lives in ${RUN_DIR}/market-data.env (written by market-data-configure) and is applied
# to every Compose call of these operations, so that no call recreates market-data with another configuration.

# The file name is relative to RUN_DIR, which run-set.sh sets after sourcing this file.
MD_ENV_NAME=market-data.env
MD_CONFIG_KEY_PATTERN='^(MARKET_DATA_MODE|MARKET_INSTRUMENT|MARKET_TIMEFRAMES|REPLAY_START_TIME|REPLAY_CANDLES_PER_SECOND|REPLAY_ON_RESTART|GENERATOR_SEED|GENERATOR_CANDLE_INTERVAL_MS|GENERATOR_HISTORY_CANDLES)$'
MD_NAME_PATTERN='^[a-z0-9-]+$'
MD_WAIT_S=180
MD_RUN_TIMEOUT_S=90
MD_DATABASE=(psql -h 127.0.0.1 -U market_data -d market_data -At -F'|')
MD_MISSING_DIRECTORY=/nonexistent-histdata-directory

# md_arg KEY ARGS...: the value of KEY among the KEY=VALUE arguments (empty when absent).
md_arg() {
  local key="$1" pair
  shift
  for pair in "$@"; do
    [[ "${pair%%=*}" == "${key}" ]] && { echo "${pair#*=}"; return 0; }
  done
  echo ""
}

# md_name KEY ARGS...: a fact file name argument (lower case, digits, hyphens), or failure.
md_name() {
  local value
  value="$(md_arg "$@")"
  [[ "${value}" =~ ${MD_NAME_PATTERN} ]] || { echo "invalid name for $1: '${value}'" >&2; return 1; }
  echo "${value}"
}

md_env() {
  [[ -f "${RUN_DIR}/${MD_ENV_NAME}" ]] || return 0
  set -a
  # shellcheck disable=SC1090
  source "${RUN_DIR}/${MD_ENV_NAME}"
  set +a
}

md_wait() { set_compose up -d --no-deps --wait --wait-timeout "${MD_WAIT_S}" market-data; }

# market-data-configure KEY=VALUE...: the configuration of market-data from now on (the set's defaults plus these
# values); market-data is stopped and created again with it, not started (market-data-start starts it).
md_configure() {
  local pair
  : >"${RUN_DIR}/${MD_ENV_NAME}.new"
  for pair in "$@"; do
    if [[ "${pair%%=*}" =~ ${MD_CONFIG_KEY_PATTERN} ]]; then
      echo "${pair}" >>"${RUN_DIR}/${MD_ENV_NAME}.new"
    else
      echo "not a market-data setting: ${pair%%=*}" >&2
      return 1
    fi
  done
  mv "${RUN_DIR}/${MD_ENV_NAME}.new" "${RUN_DIR}/${MD_ENV_NAME}"
  (md_env && set_compose stop market-data && set_compose up --no-deps --force-recreate --no-start market-data)
}

md_start() { (md_env && set_compose start market-data && md_wait); }
md_stop() { (md_env && set_compose stop market-data); }
# A restart that also starts a container that was only created (market-data-configure): stop, start, wait.
md_restart() { (md_env && set_compose stop market-data && set_compose start market-data && md_wait); }

# The set's whole stack stopped and started again with its volumes (`make down && make up` for this service).
md_stack_restart() {
  (md_env && set_compose stop market-data kafka postgres &&
    set_compose up -d --wait --wait-timeout "${MD_WAIT_S}" market-data)
}

# The set's stack on an empty database (`make clean && make up` for this service): PostgreSQL loses its volume.
md_stack_clean() {
  (
    md_env
    set_compose rm --stop --force market-data postgres || return 1
    docker volume rm "${PROJECT}_postgres-data" || return 1
    set_compose up -d --wait --wait-timeout "${MD_WAIT_S}" market-data
  )
}

# market-data-import IMPORT_NAME=<fact> IMPORT_DIR=<fixtures|run-<dir>|unset|missing> [IMPORT_REPLACE=1]:
# `make import-histdata` against the set's project; its output goes to facts/<name>.log, its exit code to
# facts/<name>.exit (the operation itself succeeds when the command ran).
md_import() {
  local name directory_key directory code extra=()
  name="$(md_name IMPORT_NAME "$@")" || return 1
  directory_key="$(md_arg IMPORT_DIR "$@")"
  case "${directory_key}" in
    fixtures) directory="${ROOT}/tests/fixtures/histdata" ;;
    run-*) directory="${RUN_DIR}/data/${directory_key#run-}" ;;
    unset) directory="" ;;
    missing) directory="${MD_MISSING_DIRECTORY}" ;;
    *) echo "unknown IMPORT_DIR '${directory_key}'" >&2; return 1 ;;
  esac
  [[ "$(md_arg IMPORT_REPLACE "$@")" == 1 ]] && extra=("IMPORT_ARGS=--replace")
  (
    md_env
    make -C "${ROOT}" --no-print-directory import-histdata "COMPOSE=${COMPOSE}" \
      "SECRETS_DIR=${SECRETS}" LOCAL_ENV_FILE= "HISTDATA_DIR=${directory}" "${extra[@]}"
  ) >"${FACTS}/${name}.log" 2>&1
  code=$?
  echo "${code}" >"${FACTS}/${name}.exit"
  docker ps -a -q --filter "label=${PROJECT_LABEL}=${PROJECT}" --filter "label=${SERVICE_LABEL}=market-data-import" |
    wc -l >"${FACTS}/${name}.containers"
}

# market-data-dump DUMP_NAME=<fact> [ROW_TIME=<csv time>]: rows and checksums of imported_candles per instrument and the
# rows of import_files (facts/<name>.txt); with ROW_TIME also the stored close of that EURUSD row.
md_dump() {
  local name row_time password
  name="$(md_name DUMP_NAME "$@")" || return 1
  row_time="$(md_arg ROW_TIME "$@")"
  password="$(cat "${SECRETS}/db_market_data_password")"
  set_compose exec -T -e "PGPASSWORD=${password}" postgres "${MD_DATABASE[@]}" \
    -c "select 'rows', instrument, count(*) from imported_candles group by instrument order by instrument" \
    -c "select 'checksum', instrument, md5(string_agg(open_time::text || '/' || open::text || '/' || high::text || '/' || low::text || '/' || close::text, ',' order by open_time)) from imported_candles group by instrument order by instrument" \
    -c "select 'file', file_name, size_bytes, sha256, rows, first_time, last_time from import_files order by file_name" \
    >"${FACTS}/${name}.txt" 2>&1 || return 1
  [[ -z "${row_time}" ]] && return 0
  [[ "${row_time}" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}$ ]] || return 1
  set_compose exec -T -e "PGPASSWORD=${password}" postgres "${MD_DATABASE[@]}" \
    -c "select 'row', close from imported_candles where instrument = 'EURUSD' and open_time = '${row_time/T/ }'" \
    >"${FACTS}/${name}-row.txt" 2>&1
}

# `make replay-reset` with market-data stopped, then market-data started again (AC-I3-10).
md_replay_reset() {
  (
    md_env
    set_compose stop market-data || return 1
    make -C "${ROOT}" --no-print-directory replay-reset "COMPOSE=${COMPOSE}" "SECRETS_DIR=${SECRETS}" LOCAL_ENV_FILE= \
      "MARKET_INSTRUMENT=${MARKET_INSTRUMENT:-EURUSD}" || return 1
    set_compose start market-data && md_wait
  )
}

# market-data-run RUN_NAME=<fact> KEY=VALUE...: a one-off market-data process of the set's image and configuration with
# these settings changed (NC-I3-01, NC-I3-03); output in facts/<name>.log, exit code in facts/<name>.exit.
md_run() {
  local name pair code overrides=()
  name="$(md_name RUN_NAME "$@")" || return 1
  for pair in "$@"; do
    [[ "${pair%%=*}" == RUN_NAME ]] && continue
    [[ "${pair%%=*}" =~ ${MD_CONFIG_KEY_PATTERN} ]] || { echo "not a market-data setting: ${pair%%=*}" >&2; return 1; }
    overrides+=(-e "${pair}")
  done
  (md_env && timeout "${MD_RUN_TIMEOUT_S}" "${COMPOSE_CMD[@]}" run --rm --no-deps -T "${overrides[@]}" market-data) \
    >"${FACTS}/${name}.log" 2>&1
  code=$?
  echo "${code}" >"${FACTS}/${name}.exit"
}

declare -A SET_OPS=(
  [market-data-configure]="md_configure"
  [market-data-start]="md_start"
  [market-data-stop]="md_stop"
  [market-data-restart]="md_restart"
  [market-data-stack-restart]="md_stack_restart"
  [market-data-stack-clean]="md_stack_clean"
  [market-data-import]="md_import"
  [market-data-dump]="md_dump"
  [market-data-replay-reset]="md_replay_reset"
  [market-data-run]="md_run"
)
