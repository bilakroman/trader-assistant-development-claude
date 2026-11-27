# Host operations the checks of the strategy-execution set may request through the bridge (acceptance/bridge.py).
# Sourced by run-set.sh: `set_compose` is the Compose command line of the set's project; RUN_DIR and FACTS are the paths
# of the run (set by run-set.sh after sourcing this file). The arguments of a request arrive as KEY=VALUE words.

SE_WAIT_S=120
SE_NAME_PATTERN='^[a-z0-9-]+$'
# Every process of the container as "pid ppid command line" (the image has no ps).
SE_PROC_LIST='for d in /proc/[0-9]*; do p=${d#/proc/}; if read -r _ _ _ ppid _ < "$d/stat" 2>/dev/null; then printf "%s %s %s\n" "$p" "$ppid" "$(tr "\0" " " < "$d/cmdline" 2>/dev/null)"; fi; done'
# A run process is a child of the executor's main process (PID 1); the resource tracker of multiprocessing is not.
SE_RUN_PROCESSES='NF >= 3 && $2 == 1 && $0 !~ /resource_tracker/ { print $1 }'

# se_name KEY ARGS...: the value of KEY among the KEY=VALUE arguments, a fact file name (lower case, digits, hyphens).
se_name() {
  local key="$1" pair
  shift
  for pair in "$@"; do
    if [[ "${pair%%=*}" == "${key}" && "${pair#*=}" =~ ${SE_NAME_PATTERN} ]]; then
      echo "${pair#*=}"
      return 0
    fi
  done
  echo "missing or invalid ${key}" >&2
  return 1
}

se_container() { set_compose ps -q strategy-execution; }

# executor-processes FACT=<name>: the process list of strategy-execution in facts/<name>.txt, the run processes in
# facts/<name>.runs (one pid per line).
se_processes() {
  local name cid
  name="$(se_name FACT "$@")" || return 1
  cid="$(se_container)"
  [[ -n "${cid}" ]] || return 1
  docker exec "${cid}" sh -c "${SE_PROC_LIST}" >"${FACTS}/${name}.txt" || return 1
  awk "${SE_RUN_PROCESSES}" "${FACTS}/${name}.txt" >"${FACTS}/${name}.runs"
}

# kill-run-process: SIGKILL to every run process of strategy-execution (NC-I1-05, NC-I2-04, NC-I3-07); the process list
# before is kept in facts/kill-before.txt. Fails when there is no run process.
se_kill_run_process() {
  local cid pid pids
  cid="$(se_container)"
  [[ -n "${cid}" ]] || return 1
  docker exec "${cid}" sh -c "${SE_PROC_LIST}" >"${FACTS}/kill-before.txt" || return 1
  pids="$(awk "${SE_RUN_PROCESSES}" "${FACTS}/kill-before.txt")"
  [[ -n "${pids}" ]] || return 1
  for pid in ${pids}; do docker exec "${cid}" sh -c "kill -KILL ${pid}" || return 1; done
}

# executor-logs FACT=<name>: the log of strategy-execution so far in facts/<name>.log (NC-I2-06).
se_logs() {
  local name
  name="$(se_name FACT "$@")" || return 1
  set_compose logs --no-color strategy-execution >"${FACTS}/${name}.log" 2>&1
}

se_stop() { set_compose stop "$1"; }
se_start() { set_compose up -d --no-deps --wait --wait-timeout "${SE_WAIT_S}" "$1"; }

declare -A SET_OPS=(
  [executor-processes]="se_processes"
  [kill-run-process]="se_kill_run_process"
  [executor-logs]="se_logs"
  [stop-rabbitmq]="se_stop rabbitmq"
  [start-rabbitmq]="se_start rabbitmq"
  [stop-executor]="se_stop strategy-execution"
  [start-executor]="se_start strategy-execution"
)
