#!/usr/bin/env bash
# The fast set of docs/acceptance-i3.md (`make acceptance`): replay mode on the fixture files in the ta-test project, on
# throwaway secrets and the test ports. Everything except the lines marked (R). The assertions live in the acceptance
# containers; this script only changes the stack and collects facts (see lib.sh).
# Environment: COMPOSE and PROJECT (set by `make acceptance`), ACCEPTANCE_SET=fast, ACCEPTANCE_SKIP_CLEAN_TEST=1 to keep
# other `ta-test*` projects alive (it skips the `make clean-test` part of AC-I3-01), ACCEPTANCE_SKIP_LINT=1 to skip AC-I3-20.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
source "$(dirname "${BASH_SOURCE[0]}")/lib-i3.sh"

export ACCEPTANCE_SET=fast
export ACCEPTANCE_SKIP_CLEAN_TEST="${ACCEPTANCE_SKIP_CLEAN_TEST:-0}"
STRATEGIES_FAST=(demo-h1-direction demo-message)
EXPECTED_TYPES_FAST="BUY,SELL,MESSAGE"
SLOW_RATE=20
FAST_RATE=100

# ACCEPTANCE_STEPS (space separated step names) runs only those steps against an existing stack and keeps the run directory;
# it is a tool for developing the suite, a run for acceptance never sets it. Steps: up repo generator import replay strategies
# slow other startup final lint separation. (up, repo and generator are the first three.)
want() { [[ -z "${ACCEPTANCE_STEPS:-}" || " ${ACCEPTANCE_STEPS} " == *" $1 "* ]]; }
if [[ -z "${ACCEPTANCE_STEPS:-}" ]]; then
  rm -rf "${RUN_DIR}"
  mkdir -p "${FACTS}" "${LOGS}" "${RUN_DIR}/data" "${RUN_DIR}/bridge" "${ACCOUNT}"
  chmod 700 "${ACCOUNT}"
  : >"${STACK_ENV}"
else
  rm -rf "${RUN_DIR}/bridge" "${RUN_DIR}/bridge.stop"
  mkdir -p "${RUN_DIR}/bridge"
fi

say "building and linting the acceptance image"
${COMPOSE} --profile acceptance build acceptance >"${LOGS}/build.log" 2>&1 || { tail -n 20 "${LOGS}/build.log"; exit 2; }
in_container sh /acceptance/lint.sh >"${LOGS}/lint-acceptance.log" 2>&1 || { cat "${LOGS}/lint-acceptance.log"; exit 2; }

if [[ -z "${ACCEPTANCE_STEPS:-}" ]]; then
  make_target secrets >"${LOGS}/secrets-prepare.log" 2>&1 || { cat "${LOGS}/secrets-prepare.log"; exit 2; }
  printf '%s' "${ACCOUNT_NAME}" >"${ACCOUNT}/username"
  head -c 18 /dev/urandom | base64 | tr -d '/+=\n' >"${ACCOUNT}/password"
  chmod 600 "${ACCOUNT}/username" "${ACCOUNT}/password"
  printf '%s\n%s\n%s\n' "${ACCOUNT_NAME}" "$(cat "${ACCOUNT}/password")" "$(cat "${ACCOUNT}/password")" |
    make_target set-password >"${LOGS}/set-password.log" 2>&1 || { cat "${LOGS}/set-password.log"; exit 2; }
fi
apply_stack_env

bridge_server &
bridge_pid=$!
sample_load() {
  while true; do
    uptime >>"${FACTS}/load.log"
    sleep 60 3>&-
  done
}
sample_load &
load_pid=$!
trap 'touch "${RUN_DIR}/bridge.stop"; kill "${bridge_pid}" "${load_pid}" 2>/dev/null' EXIT

# AC-I3-01: the working project of the test is simulated, so that the owner's real volumes are never touched.
if want up; then
  (unset COMPOSE; work_create)
  work_dump work-volumes-before.txt
  # 1. Generator mode, the default configuration.
  op clean make_target clean
  op secrets-generate make_target secrets
  op up make_target up
fi
if want repo; then
  op compose-check compose_check_defaults
  op audit make_target audit
  op contracts make_target contracts
fi
if want generator; then
  run_expression generator "NC_I3_05_generator"
fi

# 2. Import (market-data is stopped, as the owner stops the stack before importing), then replay mode.
if want import; then
  ${COMPOSE} stop market-data >/dev/null 2>&1
  import_scenario
  configure MARKET_DATA_MODE=replay "REPLAY_CANDLES_PER_SECOND=1" "DEFAULT_STRATEGY_ID=${STRATEGIES_FAST[0]}"
  op imp-refused import_histdata "${FIXTURES}"
  configure "REPLAY_CANDLES_PER_SECOND=${FAST_RATE}"
  init_exit_codes test-init-exit.json "${PROJECT}" kafka-init rabbitmq-init
  op inspect-replay inspect_replay_stack
  op db-isolation db_isolation
  run_checks import AC_I3_02 AC_I3_03
fi

# 3. One watched replay (AC-I3-04 .. 07), the internal endpoint, the page at the end of the data and in all timeframes.
if want replay; then
  run_checks replay AC_I3_04 AC_I3_05 AC_I3_06 AC_I3_07 NC_I3_05_replay
  # AC-I3-08 needs the page open before the replay ends. At the fast rate the end comes within 25 s, less than a loaded host
  # needs to start the browser and log in, so that check watches the replay at the slow rate.
  configure "REPLAY_CANDLES_PER_SECOND=${SLOW_RATE}"
  run_checks pages-end AC_I3_08
  configure "REPLAY_CANDLES_PER_SECOND=${FAST_RATE}"
  run_checks pages AC_I3_13
fi

# 4. The demo strategies of the fast set, from the first candle to the end of the data.
if want strategies; then
  for strategy in "${STRATEGIES_FAST[@]}"; do
    configure "DEFAULT_STRATEGY_ID=${strategy}"
    run_expression "strategy-${strategy}" "AC_I3_11 and not event_types"
  done
  CHECK_ENV=(-e "EXPECTED_EVENT_TYPES=${EXPECTED_TYPES_FAST}")
  run_expression event-types "event_types"
  CHECK_ENV=()
fi

# Development only: the (R) strategies on an existing replay stack.
if [[ -n "${ACCEPTANCE_STEPS:-}" ]] && want rstrat; then
  for strategy in demo-buy demo-sell; do
    configure "DEFAULT_STRATEGY_ID=${strategy}"
    run_expression "strategy-${strategy}" "AC_I3_11 and not event_types"
  done
  CHECK_ENV=(-e "EXPECTED_EVENT_TYPES=BUY,SELL,MARKER")
  run_expression event-types "event_types"
  CHECK_ENV=()
fi

# 5. The slow replay: warm-up, restarts, failures of the run and of the gateway.
if want slow; then
  configure "REPLAY_CANDLES_PER_SECOND=${SLOW_RATE}"
  for strategy in demo-message demo-h1-direction; do
    configure "DEFAULT_STRATEGY_ID=${strategy}"
    run_expression "warmup-${strategy}" "AC_I3_12"
  done
  run_checks restart-from-start AC_I3_09 NC_I3_07 NC_I3_08
  configure REPLAY_ON_RESTART=continue
  run_checks restart-continue AC_I3_10
  configure REPLAY_ON_RESTART= "REPLAY_CANDLES_PER_SECOND=${FAST_RATE}"
fi

# 6. Other configurations of the same stack.
if want other; then
  configure MARKET_TIMEFRAMES=M1,M5,M15 DEFAULT_STRATEGY_ID=demo-message
  run_checks unserved-timeframe NC_I3_06
  configure MARKET_TIMEFRAMES= "DEFAULT_STRATEGY_ID=${STRATEGIES_FAST[0]}" REPLAY_START_TIME=2030-01-01T00:00:00Z
  run_checks start-after-data NC_I3_02
  configure REPLAY_START_TIME= MARKET_INSTRUMENT=GBPUSD
  run_checks gbpusd AC_I3_14
  configure MARKET_INSTRUMENT=
fi

# 7. Start-up failures.
if want startup; then
  for variable_value in MARKET_DATA_MODE=other REPLAY_ON_RESTART=other REPLAY_CANDLES_PER_SECOND=-1; do
    op "nc03-${variable_value%%=*}" nc03_run "${variable_value%%=*}" "${variable_value#*=}"
  done
  nc04_scenario
  nc01_scenario
  run_checks startup NC_I3_01 NC_I3_03 NC_I3_04
  # Only now is the stack brought back: restoring it inside the scenario started a replay before NC-I3-01 read the topic.
  configure MARKET_INSTRUMENT=
fi

# 8. Everything observed, the repository and the infrastructure.
if want final; then
  run_checks contracts AC_I3_16 AC_I3_18
  init_exit_codes test-init-exit.json "${PROJECT}" kafka-init rabbitmq-init
  work_dump work-volumes-after-test.txt
  make_target down >"${LOGS}/down.log" 2>&1
fi
if want lint && [[ "${ACCEPTANCE_SKIP_LINT:-0}" != 1 ]]; then
  op lint make -C "${ROOT}" --no-print-directory lint
  run_host_checks lint AC_I3_20
fi

# 9. AC-I3-01: the simulated working project starts on its own secrets, then every test project is removed.
if want separation; then
  op work-up work_up
  init_exit_codes work-up-init-exit.json "${WORK_PROJECT}" kafka-init
  work_remove >"${LOGS}/work-remove.log" 2>&1
  if [[ "${ACCEPTANCE_SKIP_CLEAN_TEST}" != 1 ]]; then
    other_objects >"${FACTS}/other-before-clean-test.txt"
    op clean-test make -C "${ROOT}" --no-print-directory clean-test
    other_objects >"${FACTS}/other-after-clean-test.txt"
    test_objects >"${FACTS}/after-clean-test.txt"
  fi
  run_host_checks separation AC_I3_01
fi

say "result table"
${COMPOSE} --profile acceptance run --rm --no-deps -T acceptance-host python -m acceptance.reporting
exit $?
