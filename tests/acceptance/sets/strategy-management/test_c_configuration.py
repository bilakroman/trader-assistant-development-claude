"""Checks of the strategy-management set: the configuration of the strategy.

- AC-I3-11, strategy part: for each demo strategy the stack is started with `DEFAULT_STRATEGY_ID` set
  (only strategy-management restarts between the strategies, acceptance-i3.md); a start then creates a run
  of that strategy on M5 and sends its `run.start` (old: run-regression.sh started the whole stack per
  strategy and the page started the run; the events of each strategy are the strategy-execution part;
  storage, relay, markers and one strategy end to end are in their sets).
- NC-I3-04: with `DEFAULT_STRATEGY_ID=unknown-strategy` strategy-management never becomes ready (watched 40 s,
  as in the iteration 3 suite) and its log names every known strategy id (old test:
  checks/test_i3_import.py::test_NC_I3_04 with lib-i3.sh `nc04_scenario`). Afterwards the service runs again
  with the set's configuration.
"""

from __future__ import annotations

import time

import pytest

from acceptance.bridge import HostBridge
from acceptance.hostfacts import HostFacts
from acceptance.managementset import RUN_START, ExecutorRabbitPlayer, ManagementRuns, RunDriver
from acceptance.oracle import STRATEGY_IDS
from acceptance.polling_http import HealthProbe

BRIDGE_TIMEOUT_S = 300.0
INSTRUMENT = "EURUSD"
MAIN_TIMEFRAME = "M5"
COMMAND_TIMEOUT_S = 30.0
STATE_TIMEOUT_S = 30.0
ACCEPTED = 202


@pytest.mark.kind("behaviour")
def test_AC_I3_11_default_strategy_id_is_the_strategy_of_the_run(
    bridge: HostBridge, runs: ManagementRuns, executor: ExecutorRabbitPlayer, driver: RunDriver
) -> None:
    """Started with DEFAULT_STRATEGY_ID set, for each demo strategy: a start runs that strategy on M5."""
    try:
        for strategy in STRATEGY_IDS:
            driver.finish_active()
            bridge.perform("default-strategy", BRIDGE_TIMEOUT_S, {"STRATEGY": strategy})
            posted = time.monotonic()
            reply = runs.start(INSTRUMENT)
            assert reply.status_code == ACCEPTED, f"{strategy}: {reply.status_code} {reply.body}"
            run_id = str(reply.body["run_id"])
            assert (reply.body["strategy_id"], reply.body["timeframe"]) == (strategy, MAIN_TIMEFRAME), (
                f"started with DEFAULT_STRATEGY_ID={strategy}: {reply.body}"
            )
            command = executor.wait_for_command(run_id, RUN_START, COMMAND_TIMEOUT_S, posted)
            assert (command.body["strategy_id"], command.body["timeframe"]) == (strategy, MAIN_TIMEFRAME), (
                f"started with DEFAULT_STRATEGY_ID={strategy}: {command.body}"
            )
            executor.report(run_id, "running", command_id=command.command_id)
            running = runs.wait_for_state(run_id, ("running",), STATE_TIMEOUT_S)
            assert running["strategy_id"] == strategy, running
    finally:
        driver.finish_active()
        bridge.perform("default-strategy", BRIDGE_TIMEOUT_S)


@pytest.mark.kind("behaviour")
def test_NC_I3_04_unknown_default_strategy_is_never_ready(
    bridge: HostBridge, host_facts: HostFacts, management_ready: HealthProbe
) -> None:
    """An unknown DEFAULT_STRATEGY_ID: no readiness, and the log lists the known ids."""
    bridge.perform("unknown-strategy", BRIDGE_TIMEOUT_S)
    verdict = host_facts.text("unknown-strategy-ready.txt").strip()
    assert verdict == "not-ready", f"strategy-management became ready with an unknown strategy id ({verdict})"
    logs = host_facts.text("unknown-strategy.log")
    for known in STRATEGY_IDS:
        assert known in logs, f"the log does not list {known}:\n{logs[-800:]}"
    assert management_ready.is_ok(), "strategy-management is not ready again with the set's configuration"
