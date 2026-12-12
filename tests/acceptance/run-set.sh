#!/usr/bin/env bash
# Runs one acceptance set (docs/design-i4.md, "Acceptance suite: sets", "Running and stopping").
#
# Usage: run-set.sh <set>            build, start the set's project, run its checks, stop and remove the project
#        run-set.sh --remove <set>   remove a project kept with ACCEPTANCE_KEEP_STACK=1
#        run-set.sh --dev <service>  the dev run of one service (docs/design-i6.md, item 12; DEV-RUN.md): the set of
#                                    the service in ta-test-<set>, the service on its permanent dev image (not built),
#                                    the checks of the kinds behaviour and dev only, `compose-check --service`
#
# A service set runs in its own Compose project ta-test-<set>: deploy/compose.yaml, sets/common/compose.service-set.yaml
# (no host port, local logs, the stubs) and sets/<set>/compose.yaml, on throwaway secrets in
# secrets/deploy/test/<project> of the main working copy, removed with the project. The
# system set runs in ta-test on the test ports (working port + 10000), as in iteration 3. sets/<set>/set.env says what to
# build and start. The project is ALWAYS removed with its volumes and networks on exit, on a failure and on SIGINT or
# SIGTERM (trap), and a leftover project of the same name is removed at start; only ta-test* names are ever touched.
#
# Everything a check asserts runs in the acceptance container (no Docker socket there, AGENTS.md rule 9). A check that
# needs the host to act writes a request file (tests/acceptance/acceptance/bridge.py); the bridge loop below performs
# the operations of sets/<set>/ops.sh and the built-in `collect-containers` (the facts of AC-I4-03).
#
# Hooks of sets/<set>/ops.sh (optional functions, used by the system set): `set_prepare` runs before the start,
# `set_start` replaces the default start (`up -d` and the wait), `set_finish` runs after the checks while the project
# still exists. set.env may name SET_HOST_CHECKS (a directory of checks run in a second session in the service
# `acceptance-host` on the host network, while the stack runs) and SET_FINAL_CHECKS (a directory of checks run after
# `set_finish` in a container without network, on the facts only).
#
# Output: per-check results and failures on the console; tests/acceptance/.runs/<set>/summary.txt and the full logs
# next to it (logs/, facts/, results.jsonl, checks.txt, failures.txt, load.log), the journal of named blocks journal.csv
# and the time of every check durations.txt (JOURNAL.md); a copy of the journal, the durations and the summary goes to
# the history ${RUN_HISTORY_DIR:-~/.claude/run-history}/<set>/<run id>/, which no tool removes.
# Environment: ACCEPTANCE_KEEP_STACK=1 keeps the project for debugging; ACCEPTANCE_FORCE_FAIL=1 makes the check
# AC-I4-05 fail on purpose; ACCEPTANCE_LINT_DONE=1 skips the lint of the acceptance code (run-sets.sh lints once).
set -uo pipefail

# A runner started in the background of a script inherits SIGINT as ignored, and bash cannot trap a signal that was
# ignored when it started: start again with the default dispositions, so that the trap below always works (AC-I4-05).
if [[ -z "${RUN_SET_SIGNALS_RESET:-}" ]] && env --default-signal=INT true 2>/dev/null; then
  RUN_SET_SIGNALS_RESET=1 exec env --default-signal=INT,TERM bash "${BASH_SOURCE[0]}" "$@"
fi

# The run's own output: a signal handled while a step runs would otherwise write the lines of interrupt and on_exit
# into that step's log (the redirection of the `step` call).
exec {RUN_OUT}>&1 {RUN_ERR}>&2

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ACCEPTANCE_DIR="${ROOT}/tests/acceptance"
SETS_DIR="${ACCEPTANCE_DIR}/sets"
KNOWN_SETS=(market-data strategy-execution strategy-management strategy-outcomes gateway web system)
TEST_PROJECT_PATTERN='^ta-test(-[a-z0-9]+)*$'
SYSTEM_PROJECT="ta-test"
TEST_PORT_OFFSET=10000
PROJECT_LABEL="com.docker.compose.project"
SERVICE_LABEL="com.docker.compose.service"
WAIT_READY_S=300
STEP_STOP_S=10
STEP_STOP_POLL_S=0.2
CHECK_TIMEOUT_S=2400
SAMPLE_INTERVAL_S=15
BRIDGE_POLL_S=0.5
NO_TESTS_COLLECTED=5
EXIT_USAGE=2
ACCOUNT_NAME=acceptance
ACCEPTANCE_IMAGE="trader-assistant/acceptance:local"

say() { echo "[run-set] $*"; }

usage_known() {
  echo "known sets: ${KNOWN_SETS[*]}" >&2
}

is_known() {
  local name
  for name in "${KNOWN_SETS[@]}"; do [[ "${name}" == "$1" ]] && return 0; done
  return 1
}

# --- arguments: nothing touches Docker before the set name is known (NC-I4-03) --------------------------------------
REMOVE_ONLY=0
DEV_SERVICE=""
# The dev run (item 12 of docs/design-i6.md): the kinds it runs, the host load above which it does not start (D-082),
# the overlay that puts the permanent dev image in place of the prod image without a build.
DEV_KINDS="behaviour,dev"
DEV_LOAD_MAX=5
DEV_LOAD_FILE="${ACCEPTANCE_LOADAVG_FILE:-/proc/loadavg}"
DEV_OVERLAY_DIR="${ROOT}/deploy/dev"
DEV_RUN_OVERLAY="${SETS_DIR}/common/compose.dev-run.yaml"

# The sets whose SET_SERVICES name the service as a word (a stub is stub-<service>, another word).
sets_of_service() {
  local file
  for file in "${SETS_DIR}"/*/set.env; do
    (
      # shellcheck source=sets/strategy-outcomes/set.env
      source "${file}"
      [[ "${SET_MODE}" == service && " ${SET_SERVICES} " == *" $1 "* ]] && basename "$(dirname "${file}")"
    )
  done
  return 0
}

# The services that have a dev overlay (deploy/dev/<service>.yaml) and one service set: the services of the dev run.
dev_services() {
  local file service
  for file in "${DEV_OVERLAY_DIR}"/*.yaml; do
    service="$(basename "${file}" .yaml)"
    [[ "$(sets_of_service "${service}" | wc -l)" -eq 1 ]] && echo "${service}"
  done
  return 0
}

# The host load rule (D-082): the dev run does not start above load 5.
dev_load_allows() {
  local load
  read -r load _ <"${DEV_LOAD_FILE}" || { echo "cannot read the host load from ${DEV_LOAD_FILE}" >&2; return 1; }
  if awk -v load="${load}" -v max="${DEV_LOAD_MAX}" 'BEGIN { exit !(load > max) }'; then
    echo "refused: the host load is ${load} (1-minute average), above ${DEV_LOAD_MAX} (D-082); start again when it is lower" >&2
    return 1
  fi
  return 0
}

case "${1:-}" in
  --remove)
    REMOVE_ONLY=1
    shift
    ;;
  --dev)
    DEV_SERVICE="${2:-}"
    if [[ -z "${DEV_SERVICE}" || -z "$(dev_services | grep -Fx -- "${DEV_SERVICE}")" ]]; then
      echo "usage: run-set.sh --dev <service>; unknown service '${DEV_SERVICE}'" >&2
      echo "services of the dev run: $(dev_services | tr '\n' ' ')" >&2
      exit "${EXIT_USAGE}"
    fi
    dev_load_allows || exit 1
    DEV_IMAGE="trader-assistant/${DEV_SERVICE}:dev"
    if ! DEV_IMAGE_ID="$(docker image inspect -f '{{.Id}}' "${DEV_IMAGE}" 2>/dev/null)"; then
      echo "the permanent dev image ${DEV_IMAGE} does not exist; the dev run does not build it." >&2
      echo "build it with the dev stack first: make dev-up SERVICES=${DEV_SERVICE} (then make dev-down)" >&2
      exit 1
    fi
    set -- "$(sets_of_service "${DEV_SERVICE}")"
    ;;
esac
SET="${1:-}"
if [[ -z "${SET}" ]]; then
  echo "usage: run-set.sh [--remove] <set>" >&2
  usage_known
  exit "${EXIT_USAGE}"
fi
if ! is_known "${SET}"; then
  echo "unknown set '${SET}'" >&2
  usage_known
  exit "${EXIT_USAGE}"
fi
SET_DIR="${SETS_DIR}/${SET}"
# shellcheck source=sets/strategy-outcomes/set.env
source "${SET_DIR}/set.env"
# The time the checks of one session may take (the system set's main session runs about half an hour).
CHECK_TIMEOUT_S="${ACCEPTANCE_CHECK_TIMEOUT_S:-${SET_CHECK_TIMEOUT_S:-${CHECK_TIMEOUT_S}}}"
declare -A SET_OPS=()
if [[ -f "${SET_DIR}/ops.sh" ]]; then
  # shellcheck source=sets/strategy-outcomes/ops.sh
  source "${SET_DIR}/ops.sh"
fi
# shellcheck source=sets/common/ops.sh
source "${SETS_DIR}/common/ops.sh"

if [[ "${SET_MODE}" == system ]]; then PROJECT="${SYSTEM_PROJECT}"; else PROJECT="ta-test-${SET}"; fi
# The guard of the set runner: only test projects (tools/stack/guard.sh does not know ta-test-<set> names, CR-T-I4-04-1).
if [[ ! "${PROJECT}" =~ ${TEST_PROJECT_PATTERN} || "${PROJECT}" == trader-assistant ]]; then
  echo "refused: project '${PROJECT}' is not a test project" >&2
  exit "${EXIT_USAGE}"
fi

# The name of the run: the set, or dev-<service> for the dev run (its run directory and its history).
RUN_NAME="${SET}"
[[ -n "${DEV_SERVICE}" ]] && RUN_NAME="dev-${DEV_SERVICE}"
RUN_DIR="${ACCEPTANCE_DIR}/.runs/${RUN_NAME}"
LOGS="${RUN_DIR}/logs"
FACTS="${RUN_DIR}/facts"
# The throwaway secrets of the project, removed with it.
SECRETS_ROOT="$("${ROOT}/tools/stack/secrets-root.sh")" || { echo "cannot find the secrets directory" >&2; exit "${EXIT_USAGE}"; }
SECRETS="${SECRETS_ROOT}/deploy/test/${PROJECT}"
BRIDGE="${RUN_DIR}/bridge"
SUMMARY="${RUN_DIR}/summary.txt"
JOURNAL="${RUN_DIR}/journal.csv"
DURATIONS="${RUN_DIR}/durations.txt"
# shellcheck source=journal.sh
source "${ACCEPTANCE_DIR}/journal.sh"
# The block of the journal of each stage of `step` (journal-blocks.txt).
declare -A JOURNAL_STAGE_BLOCKS=(
  [leftover]=leftover-removal [build]=image-build [lint]=acceptance-lint [secrets]=secrets [prepare]=prepare
  [start]=start [ready]=wait-ready [compose-check]=compose-check [checks]=checks:main [host-checks]=checks:host [finish]=finish
  [final-checks]=checks:final
)

# --- the Compose command line of the project ---------------------------------------------------------------------------
# The checks run against the configuration of deploy/.env.example plus the set's own; nothing comes from the shell.
unset COMPOSE KAFKA_BOOTSTRAP LOG_LEVEL GENERATOR_INSTRUMENT GENERATOR_SEED GENERATOR_START_TIME \
  GENERATOR_CANDLE_INTERVAL_MS GENERATOR_UPDATES_PER_CANDLE GENERATOR_HISTORY_CANDLES HISTORY_CAPACITY MARKET_DATA_URL \
  WS_OUT_BUFFER SESSION_IDLE_TIMEOUT_SECONDS MARKET_DATA_MODE MARKET_INSTRUMENT REPLAY_CANDLES_PER_SECOND \
  REPLAY_ON_RESTART REPLAY_START_TIME DEFAULT_STRATEGY_ID DEFAULT_STRATEGY_TIMEFRAME MARKET_TIMEFRAMES HISTDATA_DIR \
  WEB_PORT GRAFANA_PORT PROMETHEUS_PORT RABBITMQ_UI_PORT POSTGRES_PORT REDIS_PORT KAFKA_ADMIN_PORT KAFKA_UI_PORT GELF_PORT
export ACCEPTANCE_ROOT="${ROOT}" SET_RUN_DIR="${RUN_DIR}" ACCEPTANCE_SET="${SET}" SECRETS_PATH="${SECRETS}"
ACCEPTANCE_USER="$(id -u):$(id -g)"
export ACCEPTANCE_USER COMPOSE_PARALLEL_LIMIT=1 ACCEPTANCE_FORCE_FAIL="${ACCEPTANCE_FORCE_FAIL:-0}"
export SET_CANDLE_INTERVAL_MS GENERATOR_CANDLE_INTERVAL_MS="${SET_CANDLE_INTERVAL_MS}"
for pair in ${SET_STACK_ENV}; do export "${pair?}"; done

COMPOSE_FILES=(-f "${ROOT}/deploy/compose.yaml")
# The system set's stack is started by `make up` like the owner's (AC-I2-01): its Compose line has no profile, so that
# neither `up` nor `down` nor the wait for readiness sees the acceptance container; the checks run with the profile.
PROFILES=(--profile acceptance)
if [[ "${SET_MODE}" == system ]]; then
  PROFILES=()
  published=""
  for entry in WEB_PORT:8080:web GRAFANA_PORT:3000:grafana PROMETHEUS_PORT:9090:prometheus \
    RABBITMQ_UI_PORT:15672:rabbitmq POSTGRES_PORT:5432:postgres REDIS_PORT:6379:redis KAFKA_ADMIN_PORT:9094:kafka \
    KAFKA_UI_PORT:8081: GELF_PORT:12201:alloy; do
    IFS=: read -r variable port service <<<"${entry}"
    export "${variable}=$((port + TEST_PORT_OFFSET))"
    [[ -n "${service}" ]] && published+="${published:+,}${service}=$((port + TEST_PORT_OFFSET))"
  done
  # The ports of the containers table of design.md (Kafka UI belongs to the optional admin-tools profile).
  export ACCEPTANCE_PUBLISHED_PORTS="${published}"
else
  COMPOSE_FILES+=(-f "${SETS_DIR}/common/compose.service-set.yaml")
  PROFILES+=(--profile stubs)
fi
COMPOSE_FILES+=(-f "${SET_DIR}/compose.yaml")
if [[ -n "${DEV_SERVICE}" ]]; then
  # The dev overlay of the service with the working copy of this runner mounted where the dev image needs it, then
  # the overlay of the dev run that takes the build away: the permanent dev image is used as it is.
  dev_source_variable="DEV_SRC_$(tr 'a-z-' 'A-Z_' <<<"${DEV_SERVICE}")"
  export "${dev_source_variable}=${ROOT}"
  COMPOSE_FILES+=(-f "${DEV_OVERLAY_DIR}/${DEV_SERVICE}.yaml" -f "${DEV_RUN_OVERLAY}")
fi
COMPOSE_CMD=(docker compose -p "${PROJECT}" --project-directory "${ROOT}/deploy" "${COMPOSE_FILES[@]}"
  --env-file "${ROOT}/deploy/.env.example" "${PROFILES[@]}")
CHECK_CMD=("${COMPOSE_CMD[@]}" --profile acceptance)
set_compose() { "${COMPOSE_CMD[@]}" "$@"; }
# deploy/wait-ready.sh (and the Makefile targets the system set calls) read the command line from COMPOSE.
export COMPOSE="${COMPOSE_CMD[*]}"

# --- removal of the project (only ever ta-test* names) -----------------------------------------------------------------
project_objects() {
  {
    docker ps -a -q --filter "label=${PROJECT_LABEL}=${PROJECT}" | sed 's/^/container /'
    docker network ls -q --filter "label=${PROJECT_LABEL}=${PROJECT}" | sed 's/^/network /'
    docker volume ls -q --filter "label=${PROJECT_LABEL}=${PROJECT}" | sed 's/^/volume /'
  } 2>/dev/null
}

remove_project() {
  local containers networks volumes
  set_compose down --volumes --remove-orphans --timeout 10 >>"${LOGS}/down.log" 2>&1
  # One-off containers of interrupted `compose run` calls and anything else that still carries the project label.
  mapfile -t containers < <(docker ps -a -q --filter "label=${PROJECT_LABEL}=${PROJECT}")
  ((${#containers[@]} == 0)) || docker rm -f -v "${containers[@]}" >>"${LOGS}/down.log" 2>&1
  mapfile -t networks < <(docker network ls -q --filter "label=${PROJECT_LABEL}=${PROJECT}")
  ((${#networks[@]} == 0)) || docker network rm "${networks[@]}" >>"${LOGS}/down.log" 2>&1
  mapfile -t volumes < <(docker volume ls -q --filter "label=${PROJECT_LABEL}=${PROJECT}")
  ((${#volumes[@]} == 0)) || docker volume rm "${volumes[@]}" >>"${LOGS}/down.log" 2>&1
  return 0
}

if ((REMOVE_ONLY)); then
  mkdir -p "${LOGS}"
  remove_project
  leftover="$(project_objects)"
  [[ -z "${leftover}" ]] && { rm -rf -- "${SECRETS:?}"; say "project ${PROJECT} removed"; exit 0; }
  echo "${leftover}" >&2
  exit 1
fi

# --- state of the run ------------------------------------------------------------------------------------------------
STARTED_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
RUN_ID="$(date -u -d "${STARTED_AT}" +%Y%m%dT%H%M%SZ)-${RUN_NAME}"
HISTORY_DIR="${RUN_HISTORY_DIR:-${HOME:-}/.claude/run-history}/${RUN_NAME}/${RUN_ID}"
STARTED_S="${SECONDS}"
STAGE="prepare"
STATUS=1
INTERRUPTED=""
CHILD=""
BACKGROUND=()

rm -rf "${RUN_DIR}"
# run-data/secrets is the empty mount point of the secrets in the acceptance container.
mkdir -p "${LOGS}" "${FACTS}" "${BRIDGE}" "${RUN_DIR}/data" "${RUN_DIR}/stubs" "${RUN_DIR}/account" "${RUN_DIR}/secrets"
chmod 700 "${RUN_DIR}/account"
rm -rf -- "${SECRETS:?}"
(umask 077 && mkdir -p "${SECRETS}") && chmod 700 "${SECRETS}" || { echo "cannot create ${SECRETS}" >&2; exit 1; }
journal_init "${JOURNAL}" "${RUN_ID}" "${SET}" "${LOGS}/journal.log"

# step NAME COMMAND...: a long step in the background, so that SIGINT and SIGTERM are handled at once (bash runs a trap
# only after a foreground command ends, but `wait` returns as soon as a trapped signal arrives). The step is a block of
# the journal; a signal leaves it open and on_exit closes it. The step runs in its own process group (job control only
# for its start), so that on_exit stops every process of it - also the `docker compose` under a shell function - before
# the project is removed (NC-I6-01); its stdin is /dev/null, as for any background command without job control.
step() {
  local code block
  STAGE="$1"
  shift
  block="${JOURNAL_STAGE_BLOCKS[${STAGE}]:-${STAGE}}"
  journal_begin "${block}"
  set -m
  "$@" </dev/null {RUN_OUT}>&- {RUN_ERR}>&- &
  CHILD=$!
  set +m
  wait "${CHILD}"
  code=$?
  CHILD=""
  journal_end "${block}" "$(journal_result "${code}")"
  return "${code}"
}

journal_result() { if (($1 == 0)); then echo ok; else echo failed; fi; }

# --- the dev run: its image, its build, its container rules, its facts ----------------------------------------------
DEV_FACTS="${RUN_DIR}/dev-run.txt"

# The images of the set except the service's own: the service runs from its permanent dev image, which is only
# looked up (its id before and after), never built (AC-I6-15).
dev_build() {
  local name others=() id
  for name in ${SET_BUILD}; do [[ "${name}" == "${DEV_SERVICE}" ]] || others+=("${name}"); done
  id="$(docker image inspect -f '{{.Id}}' "${DEV_IMAGE}")" || return 1
  echo "dev image ${DEV_IMAGE} ${id}: present, not built"
  set_compose build "${others[@]}" acceptance || return 1
  id="$(docker image inspect -f '{{.Id}}' "${DEV_IMAGE}")" || return 1
  [[ "${id}" == "${DEV_IMAGE_ID}" ]] || { echo "the dev image changed during the build: ${id}"; return 1; }
  echo "dev image ${DEV_IMAGE} ${id}: unchanged after the build"
}

# The container rules of the service's containers on the configuration of the dev run (docs/design-i6.md, item 10);
# the tool needs only the standard library, so it runs in the acceptance image, without network.
dev_compose_check() {
  local config service code=0
  config="$(mktemp)"
  set_compose config --format json >"${config}" || { rm -f "${config}"; return 1; }
  for service in ${SET_SERVICES}; do
    [[ "${service}" == stub-* ]] && continue
    echo "compose-check --service ${service}"
    docker run --rm -i --network none --user "${ACCEPTANCE_USER}" -e PYTHONDONTWRITEBYTECODE=1 \
      -v "${ROOT}/tools/compose-check:/app:ro" -w /app "${ACCEPTANCE_IMAGE}" python -m compose_check --service "${service}" \
      <"${config}" || code=1
  done
  rm -f "${config}"
  return "${code}"
}

# The image every started container of the service runs: the dev image of the dev stack, by id (AC-I6-15).
dev_image_used() {
  local id service image ok=0
  {
    echo "service: ${DEV_SERVICE}"
    echo "set: ${SET}"
    echo "dev image: ${DEV_IMAGE} ${DEV_IMAGE_ID}"
    for id in $(docker ps -q --filter "label=${PROJECT_LABEL}=${PROJECT}"); do
      service="$(docker inspect -f "{{index .Config.Labels \"${SERVICE_LABEL}\"}}" "${id}")"
      image="$(docker inspect -f '{{.Image}}' "${id}")"
      [[ " ${SET_SERVICES} " == *" ${service} "* && "${service}" != stub-* ]] || continue
      if [[ "${image}" == "${DEV_IMAGE_ID}" ]]; then
        echo "container ${service}: ${image} (the dev image)"
      else
        echo "container ${service}: ${image} (NOT the dev image)"
        ok=1
      fi
    done
  } >>"${DEV_FACTS}"
  return "${ok}"
}

# The kinds of the tests that ran and of those left out (kinds.txt of the checks), counted.
dev_kind_counts() {
  local listing="${RUN_DIR}/kinds.txt"
  [[ -f "${listing}" ]] || { echo "kinds: no listing (the checks did not start)"; return 0; }
  awk '{ count[$1 " " $2]++ } END { for (key in count) print key ": " count[key] }' "${listing}" | sort |
    sed 's/^/kinds /'
  echo "tests: ${listing#"${ROOT}"/}"
}

# --- facts and operations for the checks -----------------------------------------------------------------------------
list_images() { docker images --format '{{.Repository}}:{{.Tag}} {{.ID}}' | sort; }

collect_containers() {
  local id
  for id in $(docker ps -a -q --filter "label=${PROJECT_LABEL}=${PROJECT}"); do
    docker inspect -f "{{index .Config.Labels \"${SERVICE_LABEL}\"}}|{{.Name}}|{{.State.Status}}|{{json .NetworkSettings.Ports}}" "${id}"
  done >"${FACTS}/containers.txt.new" && mv "${FACTS}/containers.txt.new" "${FACTS}/containers.txt"
}
SET_OPS[collect-containers]="collect_containers"

# The KEY=VALUE lines of a request (HostBridge.request arguments) become positional arguments of the operation; a line
# that is not a plain KEY=VALUE pair (no blanks, no shell characters) is rejected and logged, never evaluated.
BRIDGE_ARGUMENT_PATTERN='^[A-Z][A-Z0-9_]*=[A-Za-z0-9_.:,/+=-]*$'
bridge_loop() {
  local request name code line block
  local -a arguments
  while [[ ! -e "${RUN_DIR}/bridge.stop" ]]; do
    for request in "${BRIDGE}"/*.request; do
      [[ -e "${request}" ]] || continue
      name="$(basename "${request}" .request)"
      arguments=()
      while IFS= read -r line || [[ -n "${line}" ]]; do
        [[ -z "${line}" ]] && continue
        if [[ "${line}" =~ ${BRIDGE_ARGUMENT_PATTERN} ]]; then
          arguments+=("${line}")
        else
          echo "$(date -u +%H:%M:%S) ${name}: rejected argument ${line}" >>"${LOGS}/bridge.log"
        fi
      done <"${request}"
      rm -f "${request}"
      if [[ -n "${SET_OPS[${name}]:-}" ]]; then
        echo "$(date -u +%H:%M:%S) ${name}: ${SET_OPS[${name}]} ${arguments[*]}" >>"${LOGS}/bridge.log"
        block="$(journal_operation_block "${name}")"
        journal_begin "${block}"
        eval "${SET_OPS[${name}]}" '"${arguments[@]}"' >>"${LOGS}/bridge.log" 2>&1
        code=$?
        journal_end "${block}" "$(journal_result "${code}")"
      else
        echo "$(date -u +%H:%M:%S) unknown operation ${name}" >>"${LOGS}/bridge.log"
        code=127
      fi
      echo "${code}" >"${BRIDGE}/${name}.exit"
      touch "${BRIDGE}/${name}.done"
    done
    sleep "${BRIDGE_POLL_S}"
  done
}

# Load of the host and memory of the project's containers, every SAMPLE_INTERVAL_S (D-057 targets are recorded).
sample_load() {
  local load ids memory
  while true; do
    read -r load _ </proc/loadavg
    memory=0
    mapfile -t ids < <(docker ps -q --filter "label=${PROJECT_LABEL}=${PROJECT}")
    if ((${#ids[@]} > 0)); then
      memory="$(docker stats --no-stream --format '{{.MemUsage}}' "${ids[@]}" 2>/dev/null | awk '
        { split($1, a, /[A-Za-z]+/); value = a[1]; unit = $1; gsub(/[0-9.]/, "", unit)
          factor = (unit == "GiB") ? 1024 : (unit == "KiB" || unit == "kB") ? 1 / 1024 : (unit == "B") ? 1 / 1048576 : 1
          total += value * factor }
        END { printf "%.0f", total }')"
    fi
    echo "$(date -u +%H:%M:%S) load1=${load} containers=${#ids[@]} memory_mib=${memory:-0}" >>"${RUN_DIR}/load.log"
    sleep "${SAMPLE_INTERVAL_S}"
  done
}

# --- summary and removal, on every exit ------------------------------------------------------------------------------
write_summary() {
  local duration=$((SECONDS - STARTED_S)) leftovers="$1" kept="$2" peak_load peak_memory passed failed
  peak_load="$(awk -F'load1=' 'NF > 1 { split($2, a, " "); if (a[1] > max) max = a[1] } END { print max + 0 }' "${RUN_DIR}/load.log" 2>/dev/null)"
  peak_memory="$(awk -F'memory_mib=' 'NF > 1 { if ($2 + 0 > max) max = $2 + 0 } END { print max + 0 }' "${RUN_DIR}/load.log" 2>/dev/null)"
  passed="$(grep -c '^PASS' "${RUN_DIR}/checks.txt" 2>/dev/null)"
  failed="$(grep -c '^FAIL' "${RUN_DIR}/checks.txt" 2>/dev/null)"
  {
    echo "set: ${SET}"
    echo "project: ${PROJECT}"
    echo "result: $([[ ${STATUS} -eq 0 ]] && echo PASS || echo FAIL) (exit ${STATUS})${INTERRUPTED:+, interrupted by ${INTERRUPTED}}"
    echo "stage reached: ${STAGE}"
    echo "started: ${STARTED_AT}"
    echo "finished: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "duration: $((duration / 60)) min $((duration % 60)) s (${duration} s, including build, start and stop)"
    echo "peak load (1 min average): ${peak_load:-n/a}"
    echo "peak memory of the project's containers: ${peak_memory:-n/a} MiB"
    echo "checks: ${passed:-0} passed, ${failed:-0} failed"
    [[ -f "${RUN_DIR}/checks.txt" ]] && cat "${RUN_DIR}/checks.txt"
    if [[ -s "${RUN_DIR}/failures.txt" ]]; then
      echo "failures:"
      cat "${RUN_DIR}/failures.txt"
    fi
    if [[ "${kept}" == 1 ]]; then
      echo "project kept (ACCEPTANCE_KEEP_STACK=1)"
    else
      echo "project removed: ${leftovers:-nothing of ${PROJECT} remains}"
    fi
    echo "logs: ${RUN_DIR#"${ROOT}"/}/"
  } >"${SUMMARY}"
}

# The result of the blocks a run leaves open at its exit (NC-I6-01).
open_blocks_result() {
  if [[ -n "${INTERRUPTED}" ]]; then
    echo interrupted
  else
    journal_result "${STATUS}"
  fi
}

# A live (not zombie) process of the process group of the step?
step_group_alive() {
  ps -e -o pgid=,stat= | awk -v group="$1" '$1 == group && $2 !~ /^Z/ { found = 1 } END { exit !found }'
}

# Stop the running step: TERM to its whole process group, at most STEP_STOP_S for it to end, then KILL.
stop_step() {
  local deadline=$((SECONDS + STEP_STOP_S))
  [[ -n "${CHILD}" ]] || return 0
  kill -TERM -- "-${CHILD}" 2>/dev/null
  while step_group_alive "${CHILD}" && ((SECONDS < deadline)); do sleep "${STEP_STOP_POLL_S}"; done
  step_group_alive "${CHILD}" && kill -KILL -- "-${CHILD}" 2>/dev/null
  wait "${CHILD}" 2>/dev/null
  return 0
}

on_exit() {
  local job leftovers="" kept=0
  trap - EXIT INT TERM
  exec >&"${RUN_OUT}" 2>&"${RUN_ERR}"
  stop_step
  touch "${RUN_DIR}/bridge.stop"
  for job in "${BACKGROUND[@]}"; do kill "${job}" 2>/dev/null; done
  wait 2>/dev/null
  journal_close_open "$(open_blocks_result)"
  journal_checks "${RUN_DIR}/checks.txt"
  journal_begin stop-cleanup
  set_compose logs --no-color --timestamps >"${LOGS}/compose.log" 2>&1
  if [[ "${ACCEPTANCE_KEEP_STACK:-0}" == 1 ]]; then
    kept=1
    say "project ${PROJECT} kept (ACCEPTANCE_KEEP_STACK=1); remove it with: tests/acceptance/run-set.sh --remove ${SET}"
  else
    remove_project
    leftovers="$(project_objects | tr '\n' ' ')"
    if [[ -n "${leftovers}" ]]; then
      say "objects of ${PROJECT} could not be removed: ${leftovers}"
      STATUS=1
    else
      rm -rf -- "${SECRETS:?}"
    fi
  fi
  journal_end stop-cleanup "$([[ -z "${leftovers}" ]] && echo ok || echo failed)"
  journal_durations "${DURATIONS}" "${LOGS}/pytest.log" "${LOGS}/pytest-host.log" "${LOGS}/pytest-final.log"
  write_summary "${leftovers}" "${kept}"
  if [[ -n "${DEV_SERVICE}" ]]; then
    dev_kind_counts >>"${DEV_FACTS}"
    say "dev run of ${DEV_SERVICE}:"
    cat "${DEV_FACTS}"
  fi
  [[ -f "${RUN_DIR}/checks.txt" ]] && cat "${RUN_DIR}/checks.txt"
  if [[ -s "${RUN_DIR}/failures.txt" ]]; then
    say "failures:"
    cat "${RUN_DIR}/failures.txt"
  fi
  say "${SET}: $(sed -n 's/^result: //p' "${SUMMARY}"), $(sed -n 's/^duration: //p' "${SUMMARY}")"
  say "summary: ${SUMMARY#"${ROOT}"/}"
  if journal_history "${HISTORY_DIR}" "${JOURNAL}" "${DURATIONS}" "${SUMMARY}"; then
    say "run ${RUN_ID}: journal ${JOURNAL#"${ROOT}"/}, history ${HISTORY_DIR}"
  else
    say "run ${RUN_ID}: journal ${JOURNAL#"${ROOT}"/}, history not written (${LOGS#"${ROOT}"/}/journal.log)"
  fi
  exit "${STATUS}"
}

interrupt() {
  INTERRUPTED="$1"
  STATUS="$2"
  exec >&"${RUN_OUT}" 2>&"${RUN_ERR}"
  say "interrupted by ${INTERRUPTED} during ${STAGE}"
  exit "${STATUS}"
}

trap on_exit EXIT
trap 'interrupt SIGINT 130' INT
trap 'interrupt SIGTERM 143' TERM

fail() { # STAGE-LOG MESSAGE: show the end of a log and stop the run
  say "$2"
  tail -n 20 "$1" 2>/dev/null
  STATUS=1
  exit 1
}

# --- 1. leftover project of the same name ----------------------------------------------------------------------------
if [[ -n "$(project_objects)" ]]; then
  say "removing a leftover project ${PROJECT}"
  step leftover remove_project
fi

# --- 2. images (fixed names; a cached build is a no-op) and the lint of the acceptance code ---------------------------
# The images that exist before anything is built (AC-I4-02 compares them with those after the run); run-sets.sh lists
# them once before the first set of `make acceptance-all`, so that the images of every set run are compared.
if [[ -n "${ACCEPTANCE_IMAGES_BEFORE:-}" && -f "${ACCEPTANCE_IMAGES_BEFORE}" ]]; then
  cp "${ACCEPTANCE_IMAGES_BEFORE}" "${FACTS}/images-before.txt"
else
  list_images >"${FACTS}/images-before.txt"
fi
say "${SET}: building images"
if [[ "${SET_MODE}" == system ]]; then
  step build set_compose build >"${LOGS}/build.log" 2>&1 || fail "${LOGS}/build.log" "build failed"
  step build "${CHECK_CMD[@]}" build acceptance >>"${LOGS}/build.log" 2>&1 || fail "${LOGS}/build.log" "build failed"
elif [[ -n "${DEV_SERVICE}" ]]; then
  step build dev_build >"${LOGS}/build.log" 2>&1 || fail "${LOGS}/build.log" "build failed"
else
  # shellcheck disable=SC2086
  step build set_compose build ${SET_BUILD} acceptance >"${LOGS}/build.log" 2>&1 || fail "${LOGS}/build.log" "build failed"
fi
if [[ "${ACCEPTANCE_LINT_DONE:-0}" != 1 ]]; then
  step lint set_compose run --rm --no-deps -T acceptance sh /acceptance/lint.sh >"${LOGS}/lint.log" 2>&1 ||
    fail "${LOGS}/lint.log" "lint of the acceptance code failed"
fi

if [[ -n "${DEV_SERVICE}" ]]; then
  say "dev run of ${DEV_SERVICE}: compose-check of the set's services"
  step compose-check dev_compose_check >"${LOGS}/compose-check.log" 2>&1 ||
    fail "${LOGS}/compose-check.log" "compose-check of the dev configuration failed"
fi

# --- 3. throwaway secrets (and the application account of the system set, or of a set whose checks run a Makefile
#        target that checks the secrets, SET_ACCOUNT=1: `make import-histdata` of the market-data set) ----------------
step secrets make -C "${ROOT}" --no-print-directory secrets "SECRETS_DIR=${SECRETS}" >"${LOGS}/secrets.log" 2>&1 ||
  fail "${LOGS}/secrets.log" "secrets could not be generated"
if [[ "${SET_MODE}" == system || "${SET_ACCOUNT:-0}" == 1 ]]; then
  printf '%s' "${ACCOUNT_NAME}" >"${RUN_DIR}/account/username"
  head -c 18 /dev/urandom | base64 | tr -d '/+=\n' >"${RUN_DIR}/account/password"
  chmod 600 "${RUN_DIR}/account/username" "${RUN_DIR}/account/password"
  printf '%s\n%s\n%s\n' "${ACCOUNT_NAME}" "$(cat "${RUN_DIR}/account/password")" "$(cat "${RUN_DIR}/account/password")" |
    make -C "${ROOT}" --no-print-directory set-password "SECRETS_DIR=${SECRETS}" >"${LOGS}/set-password.log" 2>&1 ||
    fail "${LOGS}/set-password.log" "the account could not be set"
fi

# --- 4. start the set's row ------------------------------------------------------------------------------------------
sample_load &
BACKGROUND+=($!)
if declare -F set_prepare >/dev/null; then
  say "${SET}: preparing"
  step prepare set_prepare >"${LOGS}/prepare.log" 2>&1 || fail "${LOGS}/prepare.log" "the preparation failed"
fi
say "${SET}: starting ${SET_SERVICES:-the whole stack} in ${PROJECT}"
export WAIT_TIMEOUT_S="${WAIT_READY_S}"
if declare -F set_start >/dev/null; then
  step start set_start >"${LOGS}/up.log" 2>&1 || fail "${LOGS}/up.log" "the set did not start"
else
  # The dev run never builds: the service's image is the permanent dev image, the others were built above.
  UP_OPTIONS=()
  [[ -n "${DEV_SERVICE}" ]] && UP_OPTIONS=(--no-build)
  # shellcheck disable=SC2086
  step start set_compose up -d "${UP_OPTIONS[@]}" ${SET_SERVICES} >"${LOGS}/up.log" 2>&1 ||
    fail "${LOGS}/up.log" "the set did not start"
  step ready "${ROOT}/deploy/wait-ready.sh" >>"${LOGS}/up.log" 2>&1 ||
    fail "${LOGS}/up.log" "the set did not become ready"
fi
collect_containers
cp "${FACTS}/containers.txt" "${FACTS}/containers-at-start.txt"
if [[ -n "${DEV_SERVICE}" ]]; then
  dev_image_used || fail "${DEV_FACTS}" "a container of ${DEV_SERVICE} does not run the dev image ${DEV_IMAGE_ID}"
  say "dev run of ${DEV_SERVICE}: the containers run the dev image ${DEV_IMAGE_ID}"
fi

# --- 5. checks -------------------------------------------------------------------------------------------------------
bridge_loop &
BACKGROUND+=($!)
stub_urls=""
for service in ${SET_SERVICES}; do
  [[ "${service}" == stub-* ]] && stub_urls+="${stub_urls:+,}${service#stub-}=http://${service#stub-}:8080"
done
PYTEST=(pytest -p no:cacheprovider --confcutdir=/acceptance/sets --import-mode=importlib -o addopts= -q -rN
  --durations=0 --durations-min=0)
CHECK_PATHS=(sets/common/test_set_start.py "sets/${SET}" sets/common/test_service_isolation.py sets/common/test_set_end.py)
if [[ "${SET_MODE}" == system ]]; then
  # The system set has no stub and is not a row of the isolation table (AC-I4-03): of the closing checks it runs the
  # validation of everything observed (AC-I4-14).
  CHECK_PATHS=(sets/common/test_set_start.py "sets/${SET}" sets/common/test_set_end.py::test_AC_I4_14_observed_payloads_validate)
fi
for extra in ${SET_HOST_CHECKS:-} ${SET_FINAL_CHECKS:-}; do PYTEST+=("--ignore=${extra}"); done
# The dev run selects the kinds behaviour and dev (sets/conftest.py, acceptance/kindselection.py); a set run all.
KIND_OPTIONS=()
[[ -n "${DEV_SERVICE}" ]] && KIND_OPTIONS=(-e "ACCEPTANCE_KINDS=${DEV_KINDS}")
say "${SET}: running the checks${DEV_SERVICE:+ of the kinds ${DEV_KINDS}}"
step checks timeout "${CHECK_TIMEOUT_S}" "${CHECK_CMD[@]}" run --rm --no-deps -T -e "SET_STUB_URLS=${stub_urls}" \
  "${KIND_OPTIONS[@]}" acceptance "${PYTEST[@]}" "${CHECK_PATHS[@]}" >"${LOGS}/pytest.log" 2>&1
code=$?
STAGE="checks finished"
if ((code == NO_TESTS_COLLECTED)); then
  say "${SET}: the set has no checks yet"
  code=0
fi
STATUS="${code}"

# --- 6. the set's further sessions and its finish (system set) ---------------------------------------------------------
if [[ -n "${SET_HOST_CHECKS:-}" ]]; then
  say "${SET}: running the checks on the host network"
  step host-checks timeout "${CHECK_TIMEOUT_S}" "${CHECK_CMD[@]}" run --rm --no-deps -T acceptance-host \
    "${PYTEST[@]}" "${SET_HOST_CHECKS}" >"${LOGS}/pytest-host.log" 2>&1
  code=$?
  ((STATUS != 0)) || STATUS="${code}"
fi
if declare -F set_finish >/dev/null; then
  say "${SET}: finishing"
  step finish set_finish >"${LOGS}/finish.log" 2>&1 || { say "the finish failed"; tail -n 20 "${LOGS}/finish.log"; STATUS=1; }
fi
if [[ -n "${SET_FINAL_CHECKS:-}" ]]; then
  say "${SET}: running the final checks"
  step final-checks timeout "${CHECK_TIMEOUT_S}" docker run --rm --network none --user "${ACCEPTANCE_USER}" --read-only \
    --tmpfs /tmp -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -e "ACCEPTANCE_SET=${SET}" -e ACCEPTANCE_RUN_DIR=/run-data \
    -e "PUBLISHED_PORTS=${ACCEPTANCE_PUBLISHED_PORTS:-}" -e "ACCEPTANCE_FORCE_FAIL=${ACCEPTANCE_FORCE_FAIL}" \
    -v "${ACCEPTANCE_DIR}:/acceptance:ro" -v "${RUN_DIR}:/run-data" -v "${ROOT}/contracts:/contracts:ro" \
    -w /acceptance "${ACCEPTANCE_IMAGE}" "${PYTEST[@]}" "${SET_FINAL_CHECKS}" >"${LOGS}/pytest-final.log" 2>&1
  code=$?
  ((STATUS != 0)) || STATUS="${code}"
fi
exit "${STATUS}"
