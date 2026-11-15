#!/usr/bin/env bash
# Host-side orchestrator of `make acceptance` (the Docker CLI is a stated prerequisite of the project).
#
# No container may touch the Docker socket (AGENTS.md rule 9), so this script performs every operation on the
# stack and collects raw facts (exit codes, durations, docker inspect/top/events, logs) into tests/acceptance/.run.
# The checks themselves, and every assertion, live in the acceptance container (pytest), which has no Docker access.
#
# Order is deliberate: checks that restart or reconfigure the stack come last and the default stack is restored.
# Environment: COMPOSE (docker compose command line, exported by the Makefile), PROJECT (default trader-assistant),
# ACCEPTANCE_MIN_UPTIME_S (stack uptime before `make measure`, default 300).
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT}"
: "${COMPOSE:?COMPOSE must hold the docker compose command line (run through make acceptance)}"
PROJECT="${PROJECT:-trader-assistant}"
RUN_DIR="${ROOT}/tests/acceptance/.run"
FACTS="${RUN_DIR}/facts"
LOGS="${RUN_DIR}/logs"
MIN_UPTIME_S="${ACCEPTANCE_MIN_UPTIME_S:-300}"
GITLEAKS_IMAGE="zricethezav/gitleaks:v8.30.0"
NC05_OBSERVE_MAX_S=120
NC05_SETTLE_S=15
RESTART_ENV=(GENERATOR_CANDLE_INTERVAL_MS=1000 GENERATOR_SEED=7 GENERATOR_HISTORY_CANDLES=100)
PROC_LIST='for d in /proc/[0-9]*; do p=${d#/proc/}; if read -r _ _ _ ppid _ < "$d/stat" 2>/dev/null; then printf "%s %s %s\n" "$p" "$ppid" "$(tr "\0" " " < "$d/cmdline" 2>/dev/null)"; fi; done'

# The checks run against the default configuration of docs/design.md, whatever the calling shell exports.
unset KAFKA_BOOTSTRAP LOG_LEVEL GENERATOR_INSTRUMENT GENERATOR_SEED GENERATOR_START_TIME GENERATOR_CANDLE_INTERVAL_MS \
  GENERATOR_UPDATES_PER_CANDLE GENERATOR_HISTORY_CANDLES HISTORY_CAPACITY STRATEGY_ID STRATEGY_INSTRUMENT \
  STRATEGY_TIMEFRAME MARKET_DATA_URL WS_OUT_BUFFER
ACCEPTANCE_USER="$(id -u):$(id -g)"
export ACCEPTANCE_USER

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

make_target() { make -C "${ROOT}" --no-print-directory "$@"; }
stack_restart() { make_target down && make_target up; }
stack_wait_ready() { WAIT_TIMEOUT_S=180 "${ROOT}/deploy/wait-ready.sh"; }
in_container() { ${COMPOSE} --profile acceptance run --rm --no-deps -T acceptance "$@"; }
container_state() { docker inspect -f 'running={{.State.Running}} restarts={{.RestartCount}} started={{.State.StartedAt}}' "$1"; }

# run_checks NAME ID...: one pytest session for the named checks; results are appended to the results file.
run_checks() {
  local name="$1" expression="" id
  shift
  for id in "$@"; do expression+="${expression:+ or }${id}"; done
  say "checks ${name}: $*"
  in_container pytest -k "${expression}" >"${LOGS}/pytest-${name}.log" 2>&1
  tail -n 2 "${LOGS}/pytest-${name}.log"
}

# run_stage NAME: observations that must be taken before the host acts again; judged by the check that follows.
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

scan_secrets() {
  local tree
  tree="$(mktemp -d)"
  # Tracked files plus untracked files that are not ignored: exactly what a commit would contain.
  git -C "${ROOT}" ls-files -z --cached --others --exclude-standard | tar -C "${ROOT}" --null -T - -cf - 2>/dev/null |
    tar -C "${tree}" -xf -
  docker run --rm -v "${tree}:/repo:ro" "${GITLEAKS_IMAGE}" detect --no-git --source /repo --redact --no-banner
  local code=$?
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

wait_for_uptime() {
  local uptime
  while uptime=$(($(date +%s) - UP_DONE)); ((uptime < MIN_UPTIME_S)); do
    sleep 5
  done
  echo "uptime_s=${uptime} min_uptime_s=${MIN_UPTIME_S}" >"${FACTS}/uptime-at-measure.txt"
}

measure_stack() { make_target measure | tee "${FACTS}/measure.md"; }

collect_logs_since() { # $1 = RFC 3339 time, $2 = file prefix
  local service
  for service in strategy-execution gateway; do
    ${COMPOSE} logs --no-log-prefix --since "$1" "${service}" >"${FACTS}/$2-${service}.log" 2>&1
  done
}

nc05_kill() {
  local cid pid pids
  cid="$(${COMPOSE} ps -q strategy-execution)"
  container_state "${cid}" >"${FACTS}/nc05-strategy-before.txt"
  docker exec "${cid}" sh -c "${PROC_LIST}" >"${FACTS}/nc05-procs-before.txt" || return 1
  pids="$(awk 'NF >= 3 && $2 == 1 && $0 !~ /resource_tracker/ { print $1 }' "${FACTS}/nc05-procs-before.txt")"
  [[ -n "${pids}" ]] || return 1
  for pid in ${pids}; do docker exec "${cid}" sh -c "kill -KILL ${pid}" || return 1; done
}

# Samples states and processes until the container reported unhealthy and NC05_SETTLE_S more seconds passed.
nc05_observe() {
  local cid now unhealthy_at="" deadline
  cid="$(${COMPOSE} ps -q strategy-execution)"
  deadline=$(($(date +%s) + NC05_OBSERVE_MAX_S))
  while now="$(date +%s)"; ((now < deadline)); do
    ${COMPOSE} ps -a --format '{{.Service}}|{{.State}}|{{.Health}}' | sed "s/^/${now}|/" >>"${FACTS}/nc05-samples.log"
    docker exec "${cid}" sh -c "${PROC_LIST}" | sed "s/^/${now}|/" >>"${FACTS}/nc05-procs.log"
    if [[ -z "${unhealthy_at}" ]] && grep -q "^${now}|strategy-execution|running|unhealthy" "${FACTS}/nc05-samples.log"; then
      unhealthy_at="${now}"
    fi
    [[ -n "${unhealthy_at}" ]] && ((now >= unhealthy_at + NC05_SETTLE_S)) && break
    sleep 2
  done
  container_state "${cid}" >"${FACTS}/nc05-strategy-after.txt"
}

# serve_request NAME COMMAND...: perform one operation when a running check asks for it (tests/acceptance/acceptance/bridge.py).
serve_request() {
  local name="$1" deadline=$((SECONDS + 600))
  shift
  while [[ ! -e "${RUN_DIR}/bridge/${name}.request" ]]; do
    ((SECONDS < deadline)) || return 1
    sleep 0.5
  done
  op "${name}" "$@"
  touch "${RUN_DIR}/bridge/${name}.done"
}

restart_strategy() { ${COMPOSE} restart strategy-execution && stack_wait_ready; }
restart_with_other_settings() { (export "${RESTART_ENV[@]}"; stack_restart); }

# ---------------------------------------------------------------------------------------------------------------

rm -rf "${RUN_DIR}"
mkdir -p "${FACTS}" "${LOGS}" "${RUN_DIR}/data" "${RUN_DIR}/bridge"

say "building and linting the acceptance image"
${COMPOSE} --profile acceptance build acceptance >"${LOGS}/build.log" 2>&1 || { tail -n 20 "${LOGS}/build.log"; exit 2; }
in_container sh /acceptance/lint.sh >"${LOGS}/lint-acceptance.log" 2>&1 || { cat "${LOGS}/lint-acceptance.log"; exit 2; }

# 1. AC-I1-01: clean start
op clean make_target clean
UP_BEGIN="$(date +%s)"
op up make_target up
UP_DONE="$(date +%s)"
${COMPOSE} ps -a --format json >"${FACTS}/up-ps.json"
docker events --since "$((UP_BEGIN - 1))" --until "$(($(date +%s) + 1))" --filter type=container \
  --filter "label=com.docker.compose.project=${PROJECT}" --format '{{json .}}' >"${FACTS}/up-events.jsonl"

# 2. Repository and stack facts (AC-I1-07, 08, 10)
op lint make_target lint
op contracts make_target contracts
op inspect collect_inspection ""
op secrets scan_secrets
op secrets-canary scan_canary

# 3. Checks on the fresh default stack
run_stage snapshot-history
run_checks stack AC_I1_01 AC_I1_08 AC_I1_10
run_checks live AC_I1_02 AC_I1_03 AC_I1_05 NC_I1_01 NC_I1_04

# 4. AC-I1-04 needs a run that starts after its page and consumers are in place: the check asks for the restart
serve_request restart-strategy restart_strategy &
bridge_pid=$!
run_checks events AC_I1_04
kill "${bridge_pid}" 2>/dev/null
wait "${bridge_pid}" 2>/dev/null

# 5. NC-I1-03
SINCE="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
run_stage publish-malformed-candles
op nc03-logs collect_logs_since "${SINCE}" nc03
run_checks nc03 NC_I1_03

# 6. AC-I1-09
wait_for_uptime
op measure measure_stack
op inspect-measure collect_inspection "-measure"
cp "${FACTS}/measure.md" "${RUN_DIR}/i1-resources.md"
run_checks measure AC_I1_09

# 7. NC-I1-02, then AC-I1-06 (its make down && make up also restores the stack)
container_state "$(${COMPOSE} ps -q gateway)" >"${FACTS}/nc02-gateway-before.txt"
op nc02-stop ${COMPOSE} stop market-data
run_stage probe-stopped-market-data
container_state "$(${COMPOSE} ps -q gateway)" >"${FACTS}/nc02-gateway-after.txt"
run_checks nc02 NC_I1_02
op ac06-restart stack_restart
run_checks ac06 AC_I1_06

# 8. NC-I1-05, then restore the run
op nc05-kill nc05_kill
op nc05-observe nc05_observe
run_checks nc05 NC_I1_05
op nc05-restore restart_strategy

# 9. AC-I1-11 with other generator settings, then back to the default stack
op ac11-restart restart_with_other_settings
(export "${RESTART_ENV[@]}"; run_checks ac11 AC_I1_11)
op restore-default stack_restart

# 10. AC-I1-07 judges everything validated so far; the table is the result
run_checks contracts AC_I1_07
say "result table"
in_container python -m acceptance.reporting
status=$?
if ! stack_wait_ready >"${LOGS}/final-ready.log" 2>&1; then
  say "the default stack is not healthy after the run"
  status=1
fi
exit "${status}"
