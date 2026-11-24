#!/usr/bin/env bash
# Iteration 1 and 2 checks in generator mode (`make acceptance-regression`; docs/acceptance-i3.md, AC-I3-15).
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
source "$(dirname "${BASH_SOURCE[0]}")/lib-i3.sh"

export ACCEPTANCE_SET=regression

rm -rf "${RUN_DIR}"
mkdir -p "${FACTS}" "${LOGS}" "${RUN_DIR}/data" "${RUN_DIR}/bridge" "${ACCOUNT}"
chmod 700 "${ACCOUNT}"
: >"${STACK_ENV}"

say "building and linting the acceptance image"
${COMPOSE} --profile acceptance build acceptance >"${LOGS}/build.log" 2>&1 || { tail -n 20 "${LOGS}/build.log"; exit 2; }
in_container sh /acceptance/lint.sh >"${LOGS}/lint-acceptance.log" 2>&1 || { cat "${LOGS}/lint-acceptance.log"; exit 2; }

# Throwaway secrets and account for this run (AC-I2-01: make clean && make secrets && make up, account set).
make_target secrets >"${LOGS}/secrets-prepare.log" 2>&1 || { cat "${LOGS}/secrets-prepare.log"; exit 2; }
printf '%s' "${ACCOUNT_NAME}" >"${ACCOUNT}/username"
head -c 18 /dev/urandom | base64 | tr -d '/+=\n' >"${ACCOUNT}/password"
chmod 600 "${ACCOUNT}/username" "${ACCOUNT}/password"
printf '%s\n%s\n%s\n' "${ACCOUNT_NAME}" "$(cat "${ACCOUNT}/password")" "$(cat "${ACCOUNT}/password")" |
  make_target set-password >"${LOGS}/set-password.log" 2>&1 || { cat "${LOGS}/set-password.log"; exit 2; }

bridge_server &
bridge_pid=$!
# Load average once a minute, for the report (the suite must not load a 2-3 core laptop, see AGENTS.md).
sample_load() {
  while true; do
    uptime >>"${FACTS}/load.log"
    sleep 60 3>&-
  done
}
sample_load &
load_pid=$!
trap 'touch "${RUN_DIR}/bridge.stop"; kill "${bridge_pid}" "${load_pid}" 2>/dev/null' EXIT

# 1. AC-I2-01
op clean make_target clean
op secrets-generate make_target secrets
# The Docker daemon keeps only the last few hundred events and health probes flood them, so the start events are
# recorded live while `make up` runs.
docker events --filter type=container --filter "label=com.docker.compose.project=${PROJECT}" --filter event=start \
  --filter event=die --filter event=health_status --format '{{json .}}' >"${FACTS}/up-events.jsonl" &
events_pid=$!
op up make_target up
sleep 2
kill "${events_pid}" 2>/dev/null
${COMPOSE} ps -a --format json >"${FACTS}/up-ps.json"

# 2. Repository facts (AC-I2-14) and contracts (AC-I2-13)
op audit make_target audit
op secrets scan_secrets
op secrets-history scan_history
op secrets-canary scan_canary
op contracts make_target contracts
run_stage rabbit-create
run_stage snapshot-history

# 3. The fresh stack
run_checks fresh AC_I2_01 AC_I2_02 AC_I2_03 NC_I2_01 NC_I2_02 NC_I2_03 NC_I2_08 AC_I1_02 AC_I1_03 AC_I2_05

# 4. Run life cycle
run_checks lifecycle AC_I2_06 AC_I2_07 AC_I2_20 AC_I2_08

# 5. One run that must be 10 minutes old when it is measured
run_stage ensure-run
RUN_SEEN="$(date +%s)"
run_checks resilience AC_I2_10 NC_I2_05
op admin-tools-up make_target admin-tools-up
op admin-clients admin_clients
op admin-info make_target admin-info
run_host_checks admin AC_I2_19
op admin-tools-down make_target admin-tools-down
op run-age wait_for_run_age "${RUN_SEEN}"
op measure measure_stack
op inspect-measure collect_inspection "-measure"
cp "${FACTS}/measure.md" "${RUN_DIR}/i2-resources.md"
run_checks measure AC_I2_15

# 6. Degraded dependencies, then the restart with an active run (AC-I1-06 compares the history across it)
run_checks degraded AC_I2_21 AC_I2_11
# The broker's definitions are re-applied by rabbitmq-init at every start, which removes the test queue and account:
# drain before the restart, create again after it.
run_stage rabbit-drain
run_checks restart AC_I2_09 AC_I1_06
run_stage rabbit-create

# 7. Failures
run_checks failures NC_I2_04 NC_I2_07 NC_I2_06
op inspect collect_inspection ""
op db-isolation db_isolation
run_checks isolation AC_I2_14
run_checks idle AC_I2_04
run_host_checks logs AC_I2_12

# 8. Everything observed so far
run_stage rabbit-drain
run_stage kafka-sweep
run_stage rabbit-remove
run_checks contracts AC_I2_13

# 9. AC-I1-11: other generator settings need an empty database, so the volumes go (make clean)
(export "${RESTART_ENV[@]}"; op ac1-11-restart clean_up)
(export "${RESTART_ENV[@]}"; run_checks ac1-11 AC_I1_11)
op restore-default clean_up

# 10. AC-I1-07 judges everything validated so far
run_checks final AC_I1_07

# 11. AC-I3-11 (R): the three demo strategies that are not in the fast set, in replay mode on the fixture files
${COMPOSE} stop market-data >/dev/null 2>&1
op imp-regression import_histdata "${FIXTURES}"
configure MARKET_DATA_MODE=replay REPLAY_CANDLES_PER_SECOND=100
for strategy in demo-buy demo-sell every-fifth-candle; do
  configure "DEFAULT_STRATEGY_ID=${strategy}"
  run_expression "strategy-${strategy}" "AC_I3_11 and not event_types"
done
CHECK_ENV=(-e "EXPECTED_EVENT_TYPES=BUY,SELL,MARKER")
run_expression event-types "event_types"
CHECK_ENV=()

say "result table"
in_container python -m acceptance.reporting
status=$?
if ! stack_wait_ready >"${LOGS}/final-ready.log" 2>&1; then
  say "the default stack is not healthy after the run"
  status=1
fi
exit "${status}"
